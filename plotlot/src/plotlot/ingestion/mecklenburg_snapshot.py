"""Read one exact parcel from the dated public Mecklenburg County GIS exports."""

import hashlib
import os
import re
import sqlite3
import stat
import struct
from collections.abc import Iterator
from contextlib import closing, contextmanager
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory, TemporaryFile
from typing import IO
from zipfile import BadZipFile, ZipFile

from pydantic import BaseModel, ConfigDict
from shapely import from_wkb
from shapely.errors import GEOSException
from shapely.geometry.base import BaseGeometry

from plotlot.ingestion.gis_coverage import compare_footprint, require_area_polygon


class SnapshotUnavailable(Exception):
    """No usable copy of this exact public dataset; never expose filesystem details."""


@dataclass(frozen=True, slots=True)
class Archive:
    member: str
    sha256: str
    archive_bytes: int
    member_bytes: int


PARCEL = Archive(
    "ParcelBoundary.gpkg",
    "611f7318f87ad2dd4c994f8f04131d2569700359e3509224d0e5958ae22f5639",
    65_384_221,
    133_640_192,
)
JURISDICTIONS = Archive(
    "Administrative.gpkg",
    "276d95d5d873c7c1de052dd4917a670d0111565380973996d75fe00ba1b7a392",
    12_301_937,
    19_247_104,
)
# Capture date of the pinned files, not a legal effective date or today's date.
CAPTURE_DATE = date(2026, 12, 8)


class MappedArea(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)
    name: str
    fraction: float


class ParcelMap(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)
    parcel_id: str
    snapshot_date: date
    parcel_source_sha256: str
    jurisdiction_source_sha256: str | None
    lot_area_sqft: float
    mapped_areas: tuple[MappedArea, ...]
    single_mapped_label: str | None


def _chunks(source: IO[bytes], size: int) -> Iterator[bytes]:
    remaining = size
    while remaining:
        block = source.read(min(remaining, 256 * 1024))
        if not block:
            raise SnapshotUnavailable
        remaining -= len(block)
        yield block
    if source.read(1):
        raise SnapshotUnavailable


@contextmanager
def _pinned_db(directory: Path, pin: Archive) -> Iterator[sqlite3.Connection]:
    """Private scratch payload limit: archive + member, 199,024,413 bytes at the largest pin.

    Parcel and jurisdiction databases are opened sequentially. Two simultaneous workers
    need at most 398,048,826 bytes of scratch payload, plus filesystem overhead.
    """
    try:
        path = directory / f"{pin.sha256}.zip"
        with TemporaryDirectory(prefix="plotlot-map-") as scratch:
            gpkg = Path(scratch) / "snapshot.gpkg"
            with TemporaryFile(dir=scratch) as verified:
                digest = hashlib.sha256()
                with os.fdopen(os.open(path, os.O_RDONLY | os.O_NONBLOCK), "rb") as source:
                    info = os.fstat(source.fileno())
                    if not stat.S_ISREG(info.st_mode) or info.st_size != pin.archive_bytes:
                        raise SnapshotUnavailable
                    for block in _chunks(source, pin.archive_bytes):
                        verified.write(block)
                        digest.update(block)
                if digest.hexdigest() != pin.sha256:
                    raise SnapshotUnavailable
                verified.seek(0)
                with ZipFile(verified) as archive:
                    member = archive.getinfo(pin.member)
                    if member.file_size != pin.member_bytes:
                        raise SnapshotUnavailable
                    with archive.open(member) as payload, gpkg.open("xb") as dest:
                        for block in _chunks(payload, pin.member_bytes):
                            dest.write(block)
            with closing(sqlite3.connect(f"{gpkg.as_uri()}?mode=ro&immutable=1", uri=True)) as db:
                db.execute("PRAGMA trusted_schema=OFF")
                db.execute("PRAGMA query_only=ON")
                db.execute("PRAGMA mmap_size=0")
                yield db
    except (OSError, BadZipFile, KeyError, sqlite3.Error) as exc:
        raise SnapshotUnavailable from exc


def _polygon(blob: bytes) -> BaseGeometry:
    if not isinstance(blob, bytes) or len(blob) < 9 or blob[:3] != b"GP\x00":
        raise SnapshotUnavailable
    flags = blob[3]
    envelope = (flags >> 1) & 7
    order = "<" if flags & 1 else ">"
    if flags & 0xF0 or envelope > 4 or struct.unpack_from(order + "i", blob, 4)[0] != 2264:
        raise SnapshotUnavailable
    geometry = from_wkb(blob[8 + (0, 32, 48, 48, 64)[envelope] :])
    require_area_polygon(geometry)
    return geometry


def read_parcel_map(directory: Path, pid: str) -> ParcelMap | None:
    """Exact PID only; map coverage is not a zoning determination or a price input."""
    if not re.fullmatch(r"[0-9]{8}", pid):
        return None
    try:
        with _pinned_db(directory, PARCEL) as db:
            rows = db.execute(
                "SELECT shape FROM Parcels_NoData WHERE pid=? LIMIT 2", (pid,)
            ).fetchall()
            if len(rows) != 1:
                return None
            parcel = _polygon(rows[0][0])
    except (GEOSException, ValueError) as exc:
        raise SnapshotUnavailable from exc

    try:
        with _pinned_db(directory, JURISDICTIONS) as db:
            boundaries = db.execute("SELECT name, shape FROM Jurisdictions")
            coverage = compare_footprint(
                parcel, ((name, _polygon(blob)) for name, blob in boundaries)
            )
    except (GEOSException, ValueError, SnapshotUnavailable):
        coverage = None
    return ParcelMap(
        parcel_id=pid,
        snapshot_date=CAPTURE_DATE,
        parcel_source_sha256=PARCEL.sha256,
        jurisdiction_source_sha256=JURISDICTIONS.sha256 if coverage else None,
        lot_area_sqft=parcel.area,
        mapped_areas=tuple(MappedArea(name=k, fraction=v) for k, v in coverage.area_fractions)
        if coverage
        else (),
        single_mapped_label=coverage.single_label if coverage else None,
    )
