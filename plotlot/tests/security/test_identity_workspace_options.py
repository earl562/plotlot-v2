"""Discovery and picker at the signed HTTP and restricted-role PostgreSQL boundaries."""

import asyncio
from contextlib import closing
import socket
from uuid import UUID, uuid4

from httpx import AsyncClient
import psycopg2
import pytest
import uvicorn
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession
from tests.security.owned_workspace_postgres import OwnedDatabase
from tests.security.test_workspace_admission import ORG, PATH, SIBLING, WORKSPACE, Sign

from plotlot.api import auth
from plotlot.api.main import app
from plotlot.config import settings
from plotlot.storage import db
from plotlot.storage.workspace_directory import workspace_options

OPTIONS = "/api/v1/me/workspace-options"


def bearer(sign: Sign, **claims: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {sign(claims)}"}


async def test_socket_verifies_identity_without_legacy_auth_and_enforces_revocation(
    migrated: OwnedDatabase, sign: Sign, monkeypatch: pytest.MonkeyPatch
) -> None:
    subject = str(uuid4())
    headers = bearer(sign, sub=subject)
    monkeypatch.setattr(settings, "auth_enabled", False)
    with closing(psycopg2.connect(migrated.admin_url)) as conn, conn.cursor() as cur:
        cur.execute(
            """INSERT INTO workspace_members(id,workspace_id,user_id,role,clerk_organization_id)
            VALUES (%s,%s,%s,'member',%s)""",
            (str(uuid4()), SIBLING, subject, ORG),
        )
        conn.commit()
        server = uvicorn.Server(
            uvicorn.Config(app, lifespan="off", log_config=None, access_log=False)
        )
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            port = listener.getsockname()[1]
            task = asyncio.create_task(server.serve(sockets=[listener]))
            try:
                async with asyncio.timeout(6):
                    while not server.started:
                        if task.done():
                            await task
                            pytest.fail("Uvicorn exited before accepting connections")
                        await asyncio.sleep(0.01)
                async with AsyncClient(
                    base_url=f"http://127.0.0.1:{port}", trust_env=False
                ) as http:
                    for h, status in [
                        ({}, 401),
                        ({"Authorization": "Bearer invalid"}, 401),
                        ({"Authorization": f"Bearer {sign({'exp': 1})}"}, 401),
                        ({"Authorization": f"Bearer {sign({'org_id': None})}"}, 403),
                        ({"X-User-Id": subject, "X-Tenant-Id": ORG}, 401),
                    ]:
                        r = await http.get(OPTIONS, headers=h)
                        assert r.status_code == status and "no-store" in r.headers["cache-control"]
                    r = await http.get(OPTIONS, headers=headers)
                    assert r.status_code == 200 and r.json() == {
                        "items": [
                            {
                                "workspace_id": SIBLING,
                                "name": "fixture",
                                "can_start_identity": False,
                            }
                        ],
                        "next_cursor": None,
                    }
                    cur.execute("DELETE FROM workspace_members WHERE user_id=%s", (subject,))
                    conn.commit()
                    r = await http.get(OPTIONS, headers=headers)
                    assert (r.status_code, r.json()) == (200, {"items": [], "next_cursor": None})
                    r = await http.get(
                        PATH,
                        params={"workspace_id": SIBLING, "view": "identity-picker"},
                        headers=headers,
                    )
                    assert r.status_code == 403
            finally:
                server.should_exit = True
                await asyncio.wait_for(task, 5)


async def test_untrusted_or_ambiguous_selectors_never_return_a_projection(
    client: AsyncClient, sign: Sign
) -> None:
    headers = bearer(sign)
    for q in (
        "after=foo",
        f"after={WORKSPACE.upper()}",
        f"workspace_id={WORKSPACE}",
        "org_id=org_other",
        "limit=1",
        f"after={WORKSPACE}&after={SIBLING}",
    ):
        assert (await client.get(f"{OPTIONS}?{q}", headers=headers)).status_code == 422
    base = f"{PATH}?workspace_id={WORKSPACE}&view=identity-picker"
    for q in (
        "view=legacy",
        "site_id=abc",
        "limit=1",
        "analysis_id=",
        "after=malformed",
        f"analysis_id={WORKSPACE}&after={SIBLING}",
        f"analysis_id={WORKSPACE}&analysis_id={SIBLING}",
    ):
        assert (await client.get(f"{base}&{q}", headers=headers)).status_code == 422
    assert (
        await client.get(
            PATH, params={"view": "identity-picker", "workspace_id": SIBLING}, headers=headers
        )
    ).status_code == 403


async def test_pagination_is_exclusive_and_filters_broken_joins(
    migrated: OwnedDatabase, client: AsyncClient, sign: Sign
) -> None:
    subject, project, site, other_project = (str(uuid4()) for _ in range(4))
    spaces = [str(UUID(int=n)) for n in range(1, 28)]
    analyses = [str(UUID(int=n)) for n in range(30, 57)]
    with closing(psycopg2.connect(migrated.admin_url)) as conn, conn, conn.cursor() as cur:
        for ws in spaces:
            cur.execute("INSERT INTO workspaces(id,name) VALUES (%s,'Selected')", (ws,))
            cur.execute(
                """INSERT INTO workspace_members(id,workspace_id,user_id,role,clerk_organization_id)
                    VALUES (%s,%s,%s,'analyst',%s)""",
                (str(uuid4()), ws, subject, ORG),
            )
        for proj in [project, other_project]:
            cur.execute(
                "INSERT INTO projects(id,workspace_id,name) VALUES (%s,%s,'Project')",
                (proj, spaces[0]),
            )
        cur.execute(
            "INSERT INTO sites(id,workspace_id,project_id,address) VALUES (%s,%s,%s,'Synthetic')",
            (site, spaces[0], project),
        )
        # Both malformed relations are permitted by legacy independent foreign keys.
        for aid, ws, proj in [(i, spaces[0], project) for i in analyses] + [
            (str(uuid4()), spaces[0], other_project),
            (str(uuid4()), spaces[1], project),
        ]:
            cur.execute(
                """INSERT INTO analyses(id,workspace_id,project_id,site_id,name,skill_name)
                    VALUES (%s,%s,%s,%s,'Synthetic','identity')""",
                (aid, ws, proj, site),
            )
    headers = bearer(sign, sub=subject)
    for route, params, ids, key in [
        (OPTIONS, {}, spaces, "workspace_id"),
        (PATH, {"view": "identity-picker", "workspace_id": spaces[0]}, analyses, "analysis_id"),
    ]:
        for after, expected, cursor in [
            (None, ids[:25], ids[24]),
            (ids[24], ids[25:], None),
            (ids[-1], [], None),
        ]:
            r = await client.get(
                route, headers=headers, params={**params, **({"after": after} if after else {})}
            )
            assert r.status_code == 200
            page = r.json()
            assert [i[key] for i in page["items"]] == expected
            assert page["next_cursor"] == cursor
    r = await client.get(
        PATH,
        headers=headers,
        params={"view": "identity-picker", "workspace_id": spaces[1], "analysis_id": analyses[0]},
    )
    assert r.status_code == 200 and r.json() == {
        "items": [],
        "next_cursor": None,
        "can_start_identity": True,
    }
    r = await client.get(
        PATH,
        headers=headers,
        params={"view": "identity-picker", "workspace_id": spaces[0], "analysis_id": analyses[-1]},
    )
    assert r.status_code == 200 and [i["analysis_id"] for i in r.json()["items"]] == [analyses[-1]]
    assert r.json()["next_cursor"] is None


async def test_switching_org_for_same_subject_never_combines_its_grants(
    migrated: OwnedDatabase, sign: Sign, client: AsyncClient
) -> None:
    subject = str(uuid4())
    with closing(psycopg2.connect(migrated.admin_url)) as conn, conn, conn.cursor() as cur:
        for org, ws, role in [(ORG, WORKSPACE, "viewer"), ("org_other", SIBLING, "analyst")]:
            cur.execute(
                """INSERT INTO workspace_members(id,workspace_id,user_id,role,clerk_organization_id)
                VALUES (%s,%s,%s,%s,%s)""",
                (str(uuid4()), ws, subject, role, org),
            )
    for org, ws, hint in [(ORG, WORKSPACE, False), ("org_other", SIBLING, True)]:
        r = await client.get(OPTIONS, headers=bearer(sign, sub=subject, org_id=org))
        assert r.status_code == 200 and r.json() == {
            "items": [{"workspace_id": ws, "name": "fixture", "can_start_identity": hint}],
            "next_cursor": None,
        }


async def test_directory_gucs_cannot_read_names_other_grants_or_write_and_reset_on_pool_reuse(
    sign: Sign,
) -> None:
    async with await db.get_session() as session, session.begin():
        engine = session.bind
        pid = await session.scalar(text("SELECT pg_backend_pid()"))
        assert await session.scalar(text("SELECT current_user")) == "plotlot_app"
        assert await session.scalar(
            text("""SELECT NOT rolsuper AND NOT rolbypassrls AND
            relowner<>pg_roles.oid AND relrowsecurity AND relforcerowsecurity FROM pg_roles,pg_class
            WHERE rolname=current_user AND pg_class.oid='public.workspace_members'::regclass""")
        )
        await session.execute(
            text("SELECT set_config('app.directory_subject','user_verified',true)")
        )
        assert not (await session.execute(text("SELECT workspace_id FROM workspace_members"))).all()
        await session.execute(
            text("SELECT set_config('app.directory_org',:org,true)"), {"org": ORG}
        )
        assert (
            await session.scalars(text("SELECT workspace_id FROM workspace_members"))
        ).all() == [WORKSPACE]
        assert not (await session.execute(text("SELECT id FROM workspaces"))).all()
        assert not (await session.execute(text("SELECT id FROM analyses"))).all()
        assert not (
            await session.execute(text("UPDATE workspace_members SET role='owner' RETURNING id"))
        ).all()
        assert not (await session.execute(text("DELETE FROM workspace_members RETURNING id"))).all()
        with pytest.raises(DBAPIError) as denied:
            async with session.begin_nested():
                await session.execute(
                    text("""INSERT INTO workspace_members
                    (id,workspace_id,user_id,clerk_organization_id,role)
                    VALUES (:id,:ws,'new_grant',:org,'owner')"""),
                    {"id": str(uuid4()), "ws": WORKSPACE, "org": ORG},
                )
        assert denied.value.orig.sqlstate == "42501"
    assert engine is not None
    verified = auth._configured_verifier().verify(sign({}))
    async with AsyncSession(engine) as scoped, scoped.begin():
        assert len((await workspace_options(scoped, verified, None)).items) == 1
    async with engine.connect() as reused:
        assert await reused.scalar(text("SELECT pg_backend_pid()")) == pid
        for key in ("app.tenant_id", "app.directory_subject", "app.directory_org"):
            assert (
                await reused.scalar(
                    text("SELECT nullif(current_setting(:key,true),'')"), {"key": key}
                )
                is None
            )
        assert not (await reused.execute(text("SELECT id FROM workspace_members"))).all()
        assert not (await reused.execute(text("SELECT id FROM workspaces"))).all()


async def test_discovery_names_only_signed_subject_active_org_and_grant(
    client: AsyncClient, sign: Sign
) -> None:
    response = await client.get(OPTIONS, headers={"Authorization": f"Bearer {sign({})}"})
    assert response.status_code == 200, response.text
    assert response.json() == {
        "items": [{"workspace_id": WORKSPACE, "name": "fixture", "can_start_identity": False}],
        "next_cursor": None,
    }
    assert "no-store" in response.headers["cache-control"]
    for claims in ({"sub": "unknown_role"}, {"sub": "legacy"}, {"org_id": "other"}):
        r = await client.get(OPTIONS, headers={"Authorization": f"Bearer {sign(claims)}"})
        assert (r.status_code, r.json()) == (200, {"items": [], "next_cursor": None})


async def test_picker_returns_only_joined_identifiers_and_current_capability(
    client: AsyncClient, migrated: OwnedDatabase, sign: Sign, analysis: str
) -> None:
    with closing(psycopg2.connect(migrated.admin_url)) as conn, conn.cursor() as cur:
        cur.execute("SELECT project_id,site_id FROM analyses WHERE id=%s", (analysis,))
        project, site = cur.fetchone()
    query = {"view": "identity-picker", "workspace_id": WORKSPACE, "analysis_id": analysis}
    for claims, hint in (({}, False), ({"sub": analysis}, True)):
        r = await client.get(
            PATH, params=query, headers={"Authorization": f"Bearer {sign(claims)}"}
        )
        assert r.status_code == 200
        assert r.json() == {
            "items": [
                {
                    "workspace_id": WORKSPACE,
                    "analysis_id": analysis,
                    "site_id": site,
                    "project_id": project,
                    "name": "Synthetic screen",
                }
            ],
            "next_cursor": None,
            "can_start_identity": hint,
        }
    r = await client.get(
        PATH,
        params={**query, "analysis_id": str(uuid4())},
        headers={"Authorization": f"Bearer {sign({})}"},
    )
    assert r.json() == {"items": [], "next_cursor": None, "can_start_identity": False}
