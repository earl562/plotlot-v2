"""An admitted dispatch is not authorization to disclose the result at a later time."""

from contextlib import closing
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import anyio
import jwt.api_jwt
import psycopg2
import pytest
from httpx import AsyncClient
from tests.security.owned_workspace_postgres import OwnedDatabase
from tests.security.test_workspace_admission import WORKSPACE, Sign

from plotlot.api.identity_runner import LocalRunner, RunnerFailure


@pytest.mark.parametrize(("change", "expected"), [("revoke", 403), ("expire", 401), ("move", 404)])
async def test_rechecks_scope_before_disclosure(
    change: str,
    expected: int,
    analysis: str,
    sign: Sign,
    migrated: OwnedDatabase,
    client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    started, finish = anyio.Event(), anyio.Event()

    class Paused:
        async def invoke(self, payload: bytes) -> RunnerFailure:
            started.set()
            await finish.wait()
            return RunnerFailure(ok=False, code="engine-unavailable")

    monkeypatch.setattr(LocalRunner, "configured", staticmethod(Paused))
    path = f"/api/v1/analyses/{analysis}/identity-screen"
    headers = {"Authorization": f"Bearer {sign({'sub': analysis})}"}

    async def start() -> None:
        r = await client.post(
            path,
            headers=headers,
            params={"workspace_id": WORKSPACE},
            json={"idempotency_key": str(uuid4()), "expected_revision": 0},
        )
        assert r.status_code == expected, r.text
        assert set(r.json()) == {"detail"}

    with anyio.fail_after(10):
        async with anyio.create_task_group() as tasks:
            tasks.start_soon(start)
            await started.wait()
            with closing(psycopg2.connect(migrated.admin_url)) as conn, conn, conn.cursor() as cur:
                cur.execute("SET LOCAL lock_timeout='500ms'")
                cur.execute(
                    "SELECT count(*) FROM plotlot.identity_screen_starts WHERE analysis_id=%s",
                    (analysis,),
                )
                assert cur.fetchone() == (1,)
                if change == "revoke":
                    cur.execute("DELETE FROM workspace_members WHERE user_id=%s", (analysis,))
                if change == "move":
                    new_site = str(uuid4())
                    cur.execute(
                        """INSERT INTO sites(id,workspace_id,project_id,address)
                        SELECT %s,workspace_id,project_id,'Other property' FROM analyses WHERE id=%s""",
                        (new_site, analysis),
                    )
                    cur.execute("UPDATE analyses SET site_id=%s WHERE id=%s", (new_site, analysis))
            if change == "expire":

                class Later(datetime):
                    @classmethod
                    def now(cls, tz=UTC):
                        return datetime.now(tz) + timedelta(hours=1)

                monkeypatch.setattr(jwt.api_jwt, "datetime", Later)
            finish.set()
