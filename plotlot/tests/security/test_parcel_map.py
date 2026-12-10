"""The dated GIS lookup takes identity only from a currently admitted host analysis."""

from contextlib import closing
from datetime import UTC, datetime, timedelta
import os
from pathlib import Path
from threading import BoundedSemaphore, Event
from uuid import uuid4

import anyio
import jwt.api_jwt
import psycopg2
import pytest
from httpx import AsyncClient, Response
from tests.security.owned_workspace_postgres import OwnedDatabase
from tests.security.test_workspace_admission import SIBLING, WORKSPACE, Sign

from plotlot.config import settings


def change_site(
    database: OwnedDatabase, analysis: str, pid: str, county: str, state: str | None = "NC"
) -> None:
    with closing(psycopg2.connect(database.admin_url)) as conn, conn, conn.cursor() as cur:
        cur.execute("SET LOCAL lock_timeout='500ms'")
        cur.execute(
            """UPDATE sites SET parcel_id=%s,
            facts_json=json_strip_nulls(json_build_object('county',%s::text,'state',%s::text))
            WHERE id=(SELECT site_id FROM analyses WHERE id=%s)""",
            (pid, county, state, analysis),
        )


def check(result: Response, status: int) -> None:
    assert result.status_code == status, result.text
    assert result.headers["cache-control"] == "private, no-store"
    if status != 200:
        assert set(result.json()) == {"detail"}
    if status == 404:
        assert result.json()["detail"] == "Parcel map evidence unavailable"


async def test_anonymous_never_reads_map(client: AsyncClient, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(settings, "auth_enabled", False)
    check(await client.get(f"/api/v1/analyses/{uuid4()}/parcel-map?workspace_id={WORKSPACE}"), 401)


@pytest.fixture
def configured(monkeypatch, tmp_path):
    from plotlot.api import parcel_map
    from plotlot.ingestion.mecklenburg_snapshot import ParcelMap

    monkeypatch.setattr(settings, "mecklenburg_gis_directory", tmp_path)

    def lookup(directory, pid):
        assert directory == tmp_path
        assert pid == "00504406"
        return ParcelMap(
            parcel_id=pid,
            snapshot_date="2026-12-08",
            parcel_source_sha256="a" * 64,
            jurisdiction_source_sha256="b" * 64,
            lot_area_sqft=250.0,
            mapped_areas=[
                {"name": "Cornelius", "fraction": 0.75},
                {"name": "Huntersville", "fraction": 0.25},
            ],
            single_mapped_label=None,
        )

    monkeypatch.setattr(parcel_map, "read_parcel_map", lookup)
    return lookup


async def test_signed_link_selects_map(analysis, sign: Sign, migrated, client, configured):
    path = f"/api/v1/analyses/{analysis}/parcel-map"
    params = {"workspace_id": WORKSPACE}
    headers = {"Authorization": f"Bearer {sign({})}"}  # persisted viewer
    change_site(migrated, analysis, "00504406", "mecklenburg", "North Carolina")
    result = await client.get(path, params=params, headers=headers)
    check(result, 200)
    assert result.json()["parcel_id"] == "00504406"
    assert result.json()["single_mapped_label"] is None
    check(await client.get(path, params={**params, "parcel_id": "12502601"}, headers=headers), 422)
    check(await client.get(path, params={"workspace_id": SIBLING}, headers=headers), 403)
    check(
        await client.get(
            path,
            params={"workspace_id": SIBLING},
            headers={"Authorization": f"Bearer {sign({'sub': 'other_member'})}"},
        ),
        404,
    )
    for pid, county in [("00504406", "gaston"), ("504406", "mecklenburg")]:
        change_site(migrated, analysis, pid, county)
        check(await client.get(path, params=params, headers=headers), 404)
    for state in ["VA", None]:
        change_site(migrated, analysis, "00504406", "mecklenburg", state)
        check(await client.get(path, params=params, headers=headers), 404)
    change_site(migrated, analysis, "00504406", "mecklenburg")
    with closing(psycopg2.connect(migrated.admin_url)) as conn, conn, conn.cursor() as cur:
        foreign_project = str(uuid4())
        cur.execute(
            "INSERT INTO projects(id,workspace_id,name) VALUES (%s,%s,'other')",
            (foreign_project, WORKSPACE),
        )
        cur.execute("UPDATE analyses SET project_id=%s WHERE id=%s", (foreign_project, analysis))
    check(await client.get(path, params=params, headers=headers), 404)


@pytest.mark.parametrize(
    ("change", "expected"),
    [("expire", 401), ("expire-without-hit", 401), ("revoke", 403), ("pid", 404)],
)
async def test_map_rechecks_after_worker(
    change, expected, analysis, sign, migrated, client, configured, monkeypatch
):
    from plotlot.api import parcel_map

    started, finish = Event(), Event()

    def paused(directory, pid):
        started.set()
        assert finish.wait(5)
        if change == "expire-without-hit":
            return None
        return configured(directory, pid)

    monkeypatch.setattr(parcel_map, "read_parcel_map", paused)
    change_site(migrated, analysis, "00504406", "mecklenburg")
    headers = {"Authorization": f"Bearer {sign({'sub': analysis})}"}

    async def read():
        result = await client.get(
            f"/api/v1/analyses/{analysis}/parcel-map",
            params={"workspace_id": WORKSPACE},
            headers=headers,
        )
        check(result, expected)

    async with anyio.create_task_group() as tasks:
        tasks.start_soon(read)
        try:
            assert await anyio.to_thread.run_sync(started.wait, 5)
            if change == "pid":
                change_site(migrated, analysis, "12502601", "mecklenburg")
            if change == "revoke":
                with (
                    closing(psycopg2.connect(migrated.admin_url)) as conn,
                    conn,
                    conn.cursor() as cur,
                ):
                    cur.execute("SET LOCAL lock_timeout='500ms'")
                    cur.execute("DELETE FROM workspace_members WHERE user_id=%s", (analysis,))
            if change in ("expire", "expire-without-hit"):

                class Later(datetime):
                    @classmethod
                    def now(cls, tz=UTC):
                        return datetime.now(tz) + timedelta(hours=1)

                monkeypatch.setattr(jwt.api_jwt, "datetime", Later)
        finally:
            finish.set()


async def test_timed_out_worker_cannot_queue_more_file_reads(
    analysis, sign, migrated, client, configured, monkeypatch
):
    from plotlot.api import parcel_map

    finish = Event()
    reads = []

    def slow(directory, pid):
        reads.append(pid)
        assert finish.wait(5)
        return configured(directory, pid)

    monkeypatch.setattr(parcel_map, "read_parcel_map", slow)
    monkeypatch.setattr(parcel_map, "_READ_TIMEOUT", 0.1)
    monkeypatch.setattr(parcel_map, "_SLOTS", BoundedSemaphore(1))
    change_site(migrated, analysis, "00504406", "mecklenburg")
    path = f"/api/v1/analyses/{analysis}/parcel-map"
    headers = {"Authorization": f"Bearer {sign({})}"}
    try:
        for _ in range(2):
            check(await client.get(path, headers=headers, params={"workspace_id": WORKSPACE}), 503)
        assert reads == ["00504406"]
    finally:
        finish.set()


async def test_missing_and_partial_map(analysis, sign, migrated, client, configured, monkeypatch):
    from plotlot.api import parcel_map
    from plotlot.ingestion.mecklenburg_snapshot import SnapshotUnavailable

    def missing(directory, pid):
        raise SnapshotUnavailable("private path should not be disclosed")

    def partial(directory, pid):
        return configured(directory, pid).model_copy(
            update={"jurisdiction_source_sha256": None, "mapped_areas": ()}
        )

    change_site(migrated, analysis, "00504406", "mecklenburg")
    for reader, status in [(missing, 503), (lambda directory, pid: None, 404), (partial, 200)]:
        monkeypatch.setattr(parcel_map, "read_parcel_map", reader)
        result = await client.get(
            f"/api/v1/analyses/{analysis}/parcel-map",
            params={"workspace_id": WORKSPACE},
            headers={"Authorization": f"Bearer {sign({})}"},
        )
        check(result, status)
        assert "private path" not in result.text
        if status == 200:
            assert result.json()["jurisdiction_source_sha256"] is None
            assert result.json()["lot_area_sqft"] == 250.0
            assert result.json()["mapped_areas"] == []


@pytest.mark.skipif(
    not os.environ.get("PLOTLOT_TEST_MECKLENBURG_GIS_DIRECTORY"),
    reason="The pinned public GIS archives are not shipped in Git",
)
async def test_signed_real_snapshot(analysis, sign, migrated, client, monkeypatch):
    directory = Path(os.environ["PLOTLOT_TEST_MECKLENBURG_GIS_DIRECTORY"]).resolve(strict=True)
    monkeypatch.setattr(settings, "mecklenburg_gis_directory", directory)
    for pid, single, areas in [
        ("12502601", "Charlotte", {"Charlotte": 1.0}),
        ("00504406", None, {"Cornelius": 0.7392, "Huntersville": 0.2587, "Mecklenburg": 0.0021}),
    ]:
        change_site(migrated, analysis, pid, "mecklenburg")
        response = await client.get(
            f"/api/v1/analyses/{analysis}/parcel-map",
            params={"workspace_id": WORKSPACE},
            headers={"Authorization": f"Bearer {sign({})}"},
        )
        check(response, 200)
        result = response.json()
        assert result["parcel_id"] == pid and result["lot_area_sqft"] > 0
        assert result["snapshot_date"] == "2026-12-08"
        assert result["parcel_source_sha256"] == (
            "611f7318f87ad2dd4c994f8f04131d2569700359e3509224d0e5958ae22f5639"
        )
        assert result["jurisdiction_source_sha256"] == (
            "276d95d5d873c7c1de052dd4917a670d0111565380973996d75fe00ba1b7a392"
        )
        assert result["single_mapped_label"] == single
        assert {area["name"]: area["fraction"] for area in result["mapped_areas"]} == pytest.approx(
            areas, abs=0.0001
        )
        print(response.text)
