"""Migration rollback and a real grant revocation between discovery and name resolution."""

import asyncio
from contextlib import closing
from datetime import UTC, datetime, timedelta
import os
import subprocess
import sys
from uuid import uuid4

import psycopg2
import pytest
import jwt.api_jwt
from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession
from tests.security.owned_workspace_postgres import ROOT, OwnedDatabase
from tests.security.test_workspace_admission import ORG, WORKSPACE, Sign

from plotlot.api import auth
from plotlot.storage import db
from plotlot.storage.workspace_directory import DirectoryChanged, workspace_options


@pytest.mark.parametrize("path", ["/api/v1/me/workspace-options", "/api/v1/analyses"])
@pytest.mark.parametrize(("outcome", "expected"), [("expire", 401), ("lock-timeout", 503)])
async def test_protected_listing_waits_only_briefly_and_requires_fresh_actor(
    path: str,
    outcome: str,
    expected: int,
    analysis: str,
    migrated: OwnedDatabase,
    sign: Sign,
    client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    params = (
        {"view": "identity-picker", "workspace_id": WORKSPACE} if path.endswith("/analyses") else {}
    )
    headers = {"Authorization": f"Bearer {sign({'sub': analysis})}"}
    with closing(psycopg2.connect(migrated.admin_url)) as blocker, blocker.cursor() as cur:
        cur.execute("SELECT id FROM workspace_members WHERE user_id=%s FOR UPDATE", (analysis,))
        task = asyncio.create_task(client.get(path, params=params, headers=headers))
        try:
            async with asyncio.timeout(6):
                while True:
                    cur.execute("""SELECT EXISTS (SELECT 1 FROM pg_stat_activity
                                WHERE usename='plotlot_app' AND pg_backend_pid() = ANY(pg_blocking_pids(pid)))""")
                    if cur.fetchone() == (True,):
                        break
                    if task.done():
                        await task
                        pytest.fail("Listing completed without checking the locked grant")
                    await asyncio.sleep(0.01)
                    cur.execute("SELECT pg_stat_clear_snapshot()")
                if outcome == "expire":

                    class Later(datetime):
                        @classmethod
                        def now(cls, tz=UTC):
                            return datetime.now(tz) + timedelta(hours=1)

                    monkeypatch.setattr(jwt.api_jwt, "datetime", Later)
                    blocker.commit()
                r = await task
                assert r.status_code == expected and set(r.json()) == {"detail"}
        finally:
            blocker.rollback()
            if not task.done():
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)


def test_downgrade_removes_only_directory_access_and_upgrade_restores_it(
    migrated: OwnedDatabase,
) -> None:
    def restricted_counts(visible: bool) -> None:
        with closing(psycopg2.connect(migrated.app_url)) as conn, conn.cursor() as cur:
            cur.execute(
                """SELECT set_config('app.directory_org',%s,true),
                        set_config('app.directory_subject','user_verified',true)""",
                (ORG,),
            )
            cur.execute("SELECT workspace_id FROM workspace_members")
            assert cur.fetchall() == ([(WORKSPACE,)] if visible else [])
            cur.execute("SELECT id FROM workspaces")
            assert cur.fetchall() == []
            cur.execute("SELECT set_config('app.tenant_id',%s,true)", (WORKSPACE,))
            cur.execute("SELECT user_id FROM workspace_members WHERE user_id='user_verified'")
            assert cur.fetchall() == [("user_verified",)]

    restricted_counts(True)
    subprocess.run(
        [sys.executable, "-m", "alembic", "downgrade", "018_deal_decision_revisions"],
        cwd=ROOT,
        env={
            "PATH": os.environ["PATH"],
            "DATABASE_URL": migrated.admin_url,
            "PLOTLOT_ENVIRONMENT": "test",
            "MLFLOW_TRACKING_URI": "sqlite:///:memory:",
        },
        check=True,
        timeout=90,
    )
    try:
        restricted_counts(False)
    finally:
        migrated.migrate("019_workspace_discovery")
    restricted_counts(True)


async def test_revocation_after_candidate_read_refuses_name_and_clears_rollback_scope(
    migrated: OwnedDatabase, sign: Sign
) -> None:
    subject = str(uuid4())
    verified = auth._configured_verifier().verify(sign({"sub": subject}))
    async with await db.get_session() as initial:
        engine = initial.bind
    assert engine is not None
    with closing(psycopg2.connect(migrated.admin_url)) as blocker, blocker.cursor() as cur:
        cur.execute(
            """INSERT INTO workspace_members(id,workspace_id,user_id,role,clerk_organization_id)
                        VALUES (%s,%s,%s,'analyst',%s)""",
            (str(uuid4()), WORKSPACE, subject, ORG),
        )
        blocker.commit()
        cur.execute("SELECT id FROM workspace_members WHERE user_id=%s FOR UPDATE", (subject,))
        async with engine.connect() as conn:
            pid = await conn.scalar(text("SELECT pg_backend_pid()"))
            await conn.commit()
            async with AsyncSession(conn) as scoped:

                async def read():
                    async with scoped.begin():
                        return await workspace_options(scoped, verified, None)

                task = asyncio.create_task(read())
                try:
                    async with asyncio.timeout(5):
                        while True:
                            cur.execute("SELECT pg_backend_pid()=ANY(pg_blocking_pids(%s))", (pid,))
                            if cur.fetchone() == (True,):
                                break
                            if task.done():
                                await task
                                pytest.fail("Grant wasn't locked before returning the name")
                            await asyncio.sleep(0.02)
                    cur.execute("DELETE FROM workspace_members WHERE user_id=%s", (subject,))
                    blocker.commit()
                    with pytest.raises(DirectoryChanged):
                        await task
                finally:
                    blocker.rollback()
                    if not task.done():
                        task.cancel()
                        await asyncio.gather(task, return_exceptions=True)
            assert await conn.scalar(text("SELECT pg_backend_pid()")) == pid
            assert (
                await conn.execute(
                    text("""SELECT
                nullif(current_setting('app.tenant_id',true),''),
                nullif(current_setting('app.directory_subject',true),''),
                nullif(current_setting('app.directory_org',true),'')""")
                )
            ).one() == (None, None, None)
            assert not (await conn.execute(text("SELECT id FROM workspaces"))).all()
            assert not (await conn.execute(text("SELECT id FROM workspace_members"))).all()
