"""Offline verification of two cases from the pinned county downloads; no live provider."""

import argparse
import hashlib
import json
import math
import sqlite3
import struct
from collections.abc import Iterator
from contextlib import closing, contextmanager
from pathlib import Path
from zipfile import ZipFile

from shapely import from_wkb
from shapely.geometry.base import BaseGeometry

from plotlot.ingestion.gis_coverage import compare_footprint


@contextmanager
def pinned_db(folder: Path, digest: str, member: str) -> Iterator[sqlite3.Connection]:
    with (folder / f"{digest}.zip").open("rb") as source:
        if hashlib.file_digest(source, "sha256").hexdigest() != digest:
            raise ValueError(f"wrong snapshot: {member}")
        with ZipFile(source) as archive, closing(sqlite3.connect(":memory:")) as db:
            db.deserialize(archive.read(member))
            db.execute("PRAGMA trusted_schema=OFF")
            db.execute("PRAGMA query_only=ON")
            yield db


def polygon(blob: bytes) -> BaseGeometry:
    if len(blob) < 9 or blob[:3] != b"GP\x00":
        raise ValueError("expected GeoPackage v0 geometry")
    flags = blob[3]
    envelope = (flags >> 1) & 7
    if flags & 0xF0 or envelope > 4:
        raise ValueError("unsupported GeoPackage geometry header")
    order = "<" if flags & 1 else ">"
    if struct.unpack_from(order + "i", blob, 4)[0] != 2264:
        raise ValueError("expected North Carolina State Plane, EPSG:2264")
    return from_wkb(blob[8 + (0, 32, 48, 48, 64)[envelope] :])


def verify(folder: Path) -> None:
    with pinned_db(
        folder,
        "276d95d5d873c7c1de052dd4917a670d0111565380973996d75fe00ba1b7a392",
        "Administrative.gpkg",
    ) as db:
        boundaries = [
            (name, polygon(blob))
            for name, blob in db.execute("SELECT name, shape FROM Jurisdictions")
        ]
    # These expected cases apply to this exact pair of snapshots only.
    cases = [
        ("12502601", "Charlotte", {"Charlotte": 1.0}),
        ("00504406", None, {"Cornelius": 0.73919, "Huntersville": 0.25873, "Mecklenburg": 0.00209}),
    ]
    with pinned_db(
        folder,
        "611f7318f87ad2dd4c994f8f04131d2569700359e3509224d0e5958ae22f5639",
        "ParcelBoundary.gpkg",
    ) as db:
        for pid, expected_single, expected_shares in cases:
            rows = db.execute("SELECT shape FROM Parcels_NoData WHERE pid=?", (pid,)).fetchall()
            if len(rows) != 1:
                raise ValueError("parcel ID does not match exactly one feature")
            result = compare_footprint(polygon(rows[0][0]), boundaries)
            shares = dict(result.area_fractions)
            if (
                result.single_label != expected_single
                or shares.keys() != expected_shares.keys()
                or not all(
                    math.isclose(shares[k], v, abs_tol=0.00001) for k, v in expected_shares.items()
                )
            ):
                raise ValueError(f"unexpected mapped coverage for {pid}")
            print(
                json.dumps(
                    {
                        "pid": pid,
                        "single_mapped_label": result.single_label,
                        "area_fractions": shares,
                    }
                )
            )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot_directory", type=Path)
    verify(parser.parse_args().snapshot_directory)
