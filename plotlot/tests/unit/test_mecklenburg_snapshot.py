import hashlib
import sqlite3
import tempfile
import tracemalloc
from contextlib import closing
from pathlib import Path
from zipfile import ZipFile

import pytest
from shapely.geometry import box

from plotlot.ingestion import mecklenburg_snapshot as gis


def _blob(left: int, right: int) -> bytes:
    return b"GP\0\x01" + (2264).to_bytes(4, "little") + box(left, 0, right, 10).wkb


def _archive(folder: Path, name: str, sql: str, rows: list[tuple[str, bytes]]) -> gis.Archive:
    with closing(sqlite3.connect(":memory:")) as db:
        db.execute(sql)
        table = sql.split()[2].split("(")[0]
        db.executemany(f"INSERT INTO {table} VALUES (?,?)", rows)
        payload = db.serialize()
    target = folder / "synthetic.zip"
    with ZipFile(target, "w") as z:
        z.writestr(name, payload)
    content = target.read_bytes()
    digest = hashlib.sha256(content).hexdigest()
    target.rename(folder / f"{digest}.zip")
    return gis.Archive(name, digest, len(content), len(payload))


def test_record_survives_split_and_withdrawn_jurisdiction_source(tmp_path, monkeypatch):
    parcel = _archive(
        tmp_path,
        "p",
        "CREATE TABLE Parcels_NoData(pid,shape)",
        [
            ("00504406", _blob(0, 10)),
            ("00000001", _blob(0, 2)),
            ("00000002", _blob(0, 2)),
            ("00000002", _blob(2, 10)),
        ],
    )
    admin = _archive(
        tmp_path,
        "a",
        "CREATE TABLE Jurisdictions(name,shape)",
        [
            ("A", _blob(0, 2)),
            ("B", _blob(2, 10)),
        ],
    )
    monkeypatch.setattr(gis, "PARCEL", parcel)
    monkeypatch.setattr(gis, "JURISDICTIONS", admin)
    result = gis.read_parcel_map(tmp_path, "00504406")
    assert result is not None and result.lot_area_sqft == 100
    assert result.single_mapped_label is None
    assert [(a.name, a.fraction) for a in result.mapped_areas] == [("A", 0.2), ("B", 0.8)]
    assert result.jurisdiction_source_sha256 == admin.sha256
    whole = gis.read_parcel_map(tmp_path, "00000001")
    assert whole is not None and whole.single_mapped_label == "A"
    assert gis.read_parcel_map(tmp_path, "00000002") is None
    assert gis.read_parcel_map(tmp_path, "00000003") is None
    (tmp_path / f"{admin.sha256}.zip").unlink()
    partial = gis.read_parcel_map(tmp_path, "00504406")
    assert partial is not None and partial.lot_area_sqft == 100
    assert partial.parcel_source_sha256 == parcel.sha256
    assert partial.single_mapped_label is None and not partial.mapped_areas
    assert partial.jurisdiction_source_sha256 is None
    # An identically sized substitute under the advertised name must not be read.
    (tmp_path / f"{parcel.sha256}.zip").write_bytes(b"X" * parcel.archive_bytes)
    with pytest.raises(gis.SnapshotUnavailable):
        gis.read_parcel_map(tmp_path, "00504406")


def test_malformed_id_cannot_choose_an_archive(tmp_path):
    assert gis.read_parcel_map(tmp_path, "../../foreign") is None
    assert gis.read_parcel_map(tmp_path, "００５０４４０６") is None


def test_large_verified_archive_does_not_fill_heap_or_leave_scratch(tmp_path, monkeypatch):
    pin = _archive(
        tmp_path,
        "fixed.gpkg",
        "CREATE TABLE features(id,shape)",
        [("wanted", b"small"), ("padding", bytes(12 * 1024 * 1024))],
    )
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(scratch))
    public_path = tmp_path / f"{pin.sha256}.zip"
    zip_reader = gis.ZipFile

    def replace_public_archive_before_parse(*args, **kwargs):
        # If parsing reopens the public name after hashing, this cannot return "small".
        public_path.write_bytes(b"substituted")
        return zip_reader(*args, **kwargs)

    monkeypatch.setattr(gis, "ZipFile", replace_public_archive_before_parse)
    tracemalloc.start()
    try:
        with gis._pinned_db(tmp_path, pin) as db:
            assert db.execute("SELECT shape FROM features WHERE id='wanted'").fetchone() == (
                b"small",
            )
            peak = tracemalloc.get_traced_memory()[1]
            assert peak < 5 * 1024 * 1024, f"unbounded Python buffers: {peak} bytes"
            db.execute("PRAGMA query_only=OFF")
            with pytest.raises(sqlite3.OperationalError, match="readonly"):
                db.execute("CREATE TABLE forbidden(id)")
    finally:
        tracemalloc.stop()
    assert list(scratch.iterdir()) == []
    with pytest.raises(gis.SnapshotUnavailable), gis._pinned_db(tmp_path, pin):
        pytest.fail("changed archive permitted")
    assert list(scratch.iterdir()) == []


def test_scratch_reclaimed_on_verified_member_failure(tmp_path, monkeypatch):
    good = _archive(tmp_path, "layer", "CREATE TABLE features(id,shape)", [("id", b"geometry")])
    # Deliberately pin an archive whose member fails CRC, so extraction starts then raises.
    archive = (
        (tmp_path / f"{good.sha256}.zip")
        .read_bytes()
        .replace(b"SQLite format 3", b"corrupt fixture", 1)
    )
    digest = hashlib.sha256(archive).hexdigest()
    assert digest != good.sha256
    (tmp_path / f"{digest}.zip").write_bytes(archive)
    broken = gis.Archive(good.member, digest, len(archive), good.member_bytes)
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(scratch))
    with pytest.raises(gis.SnapshotUnavailable), gis._pinned_db(tmp_path, broken):
        pytest.fail("corrupt member permitted")
    assert list(scratch.iterdir()) == []
