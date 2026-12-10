"""PlotLot workspace admission exercised through the HTTP app and migrated PostgreSQL."""

from collections.abc import AsyncIterator, Callable, Iterator, Mapping
from contextlib import closing
from datetime import UTC, datetime
from typing import Never
from uuid import uuid4

import psycopg2
import pytest
from fastapi import FastAPI, HTTPException, Request
from httpx import ASGITransport, AsyncClient
from pydantic import JsonValue
from sqlalchemy import text
from tests.security.owned_workspace_postgres import OwnedDatabase, owned_postgres
from tests.security.test_clerk_auth import _key_pair, _token, _verifier

from plotlot.api import auth
from plotlot.api.analyses import router
from plotlot.api.auth_types import Capability
from plotlot.api.workspace_admission import admit_workspace
from plotlot.config import settings
from plotlot.security.context import current_tenant_id
from plotlot.storage import db

WORKSPACE = str(uuid4())
SIBLING = str(uuid4())
ANALYSIS = str(uuid4())
ORG = "org_workspace_fixture"
PATH = "/api/v1/analyses"
type Sign = Callable[[Mapping[str, JsonValue]], str]


@pytest.fixture(scope="module")
def migrated() -> Iterator[OwnedDatabase]:
    with owned_postgres() as database:
        with closing(psycopg2.connect(database.admin_url)) as conn, conn, conn.cursor() as cur:
            for workspace, analysis in [(WORKSPACE, ANALYSIS), (SIBLING, str(uuid4()))]:
                project = str(uuid4())
                cur.execute("INSERT INTO workspaces(id,name) VALUES (%s,'fixture')", (workspace,))
                cur.execute(
                    "INSERT INTO projects(id,workspace_id,name) VALUES (%s,%s,'fixture')",
                    (project, workspace),
                )
                cur.execute(
                    """INSERT INTO analyses(id,workspace_id,project_id,name,skill_name)
                            VALUES (%s,%s,%s,'fixture','fixture')""",
                    (analysis, workspace, project),
                )
            cur.execute(
                """INSERT INTO workspace_members(id,workspace_id,user_id,role)
                        VALUES (%s,%s,'legacy','viewer')""",
                (str(uuid4()), WORKSPACE),
            )
        database.migrate("head")
        with closing(psycopg2.connect(database.admin_url)) as conn, conn, conn.cursor() as cur:
            for user, role, workspace in [
                ("user_verified", "viewer", WORKSPACE),
                ("other_member", "viewer", SIBLING),
                ("unknown_role", "invalid", WORKSPACE),
            ]:
                cur.execute(
                    """INSERT INTO workspace_members(id,workspace_id,user_id,role,clerk_organization_id)
                            VALUES (%s,%s,%s,%s,%s)""",
                    (str(uuid4()), workspace, user, role, ORG),
                )
        yield database


def test_migration_preserves_and_does_not_map_existing_members(migrated: OwnedDatabase) -> None:
    with closing(psycopg2.connect(migrated.admin_url)) as conn, conn.cursor() as cur:
        cur.execute("""SELECT column_name FROM information_schema.columns WHERE
                    table_name='workspace_members' AND column_name='clerk_organization_id'""")
        assert cur.fetchall() == [("clerk_organization_id",)]
        cur.execute(
            "SELECT user_id,clerk_organization_id FROM workspace_members WHERE user_id='legacy'"
        )
        assert cur.fetchall() == [("legacy", None)]


@pytest.fixture
async def sign(migrated: OwnedDatabase, monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[Sign]:
    key, jwk = _key_pair("local")
    verifier = _verifier(lambda _: {"keys": [jwk]})
    monkeypatch.setattr(auth, "_configured_verifier", lambda: verifier)
    monkeypatch.setattr(settings, "auth_enabled", True)
    monkeypatch.setattr(
        settings, "database_url", migrated.app_url.replace("postgresql:", "postgresql+asyncpg:")
    )
    monkeypatch.setattr(settings, "database_require_ssl", False)
    for key_name in ["_engine", "_engine_loop_id", "_session_factory"]:
        monkeypatch.setattr(db, key_name, None)

    def token(claims: Mapping[str, JsonValue]) -> str:
        return _token(
            key,
            "local",
            now=datetime.now(UTC),
            claims={"org_id": ORG, "org_role": "org:owner", **claims},
        )

    try:
        yield token
    finally:
        if db._engine is not None:
            await db._engine.dispose()


@pytest.mark.parametrize("auth_enabled", [True, False])
async def test_member_sees_only_requested_workspace(
    sign: Sign, client: AsyncClient, auth_enabled: bool, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "auth_enabled", auth_enabled)
    result = await client.get(
        PATH, params={"workspace_id": WORKSPACE}, headers={"Authorization": f"Bearer {sign({})}"}
    )
    assert result.status_code == 200, result.text
    assert [(row["workspace_id"], row["id"]) for row in result.json()] == [(WORKSPACE, ANALYSIS)]
    async with await db.get_session() as session:
        assert (await session.execute(text("SELECT id FROM analyses"))).all() == []
        assert await session.scalar(text("SELECT current_user")) == "plotlot_app"
        assert await session.scalar(
            text("""SELECT NOT rolsuper AND NOT rolbypassrls
            AND relowner <> pg_roles.oid AND relrowsecurity AND relforcerowsecurity
            FROM pg_roles, pg_class WHERE rolname=current_user
            AND pg_class.oid='public.analyses'::regclass""")
        )


@pytest.mark.parametrize("auth_enabled", [True, False])
async def test_denied_requests_do_not_read_analyses(
    sign: Sign,
    client: AsyncClient,
    migrated: OwnedDatabase,
    auth_enabled: bool,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "auth_enabled", auth_enabled)
    signed = sign({})
    monkeypatch.setattr(
        settings, "service_principal_signing_key", "offline-workspace-fixture-key-0001"
    )
    service = auth.issue_service_principal_token(
        principal_id="fixture",
        tenant_id=WORKSPACE,
        actions=frozenset({"analysis:view"}),
        ttl_seconds=60,
    )
    scenarios = [
        ("missing", "", WORKSPACE, 401),
        ("malformed", "not-a-jwt", WORKSPACE, 401),
        ("expired", sign({"exp": 1}), WORKSPACE, 401),
        ("malformed-signed-org", sign({"org_id": 7}), WORKSPACE, 401),
        ("malformed-signed-exp", sign({"exp": []}), WORKSPACE, 401),
        ("service-not-user", service, WORKSPACE, 401),
        ("absent-org", sign({"org_id": None}), WORKSPACE, 403),
        ("no-org", sign({"org_id": ""}), WORKSPACE, 403),
        ("other-org", sign({"org_id": "org_other"}), WORKSPACE, 403),
        ("other-subject", sign({"sub": "absent"}), WORKSPACE, 403),
        ("sibling-with-another-member", signed, SIBLING, 403),
        ("unmapped", sign({"sub": "legacy"}), WORKSPACE, 403),
        ("unknown-persisted-role", sign({"sub": "unknown_role"}), WORKSPACE, 403),
    ]
    # A protected-table read here would raise insufficient_privilege instead of returning a denial.
    with closing(psycopg2.connect(migrated.admin_url)) as conn, conn.cursor() as cur:
        cur.execute("REVOKE SELECT ON analyses FROM plotlot_app")
        conn.commit()
        try:
            for scenario, token, target, expected in scenarios:
                headers = {"Authorization": f"Bearer {token}"} if token else {}
                result = await client.get(PATH, params={"workspace_id": target}, headers=headers)
                assert result.status_code == expected, scenario
            for query in [
                [("workspace_id", WORKSPACE), ("workspace_id", SIBLING)],
                [("workspace_id", WORKSPACE), ("tenant_id", SIBLING)],
            ]:
                result = await client.get(
                    PATH, params=query, headers={"Authorization": f"Bearer {signed}"}
                )
                assert result.status_code == 403
        finally:
            cur.execute("GRANT SELECT ON analyses TO plotlot_app")
            conn.commit()


async def test_revoked_grant_denies_same_signed_token(
    sign: Sign, client: AsyncClient, migrated: OwnedDatabase
) -> None:
    headers = {"Authorization": f"Bearer {sign({'sub': 'revocable'})}"}
    with closing(psycopg2.connect(migrated.admin_url)) as conn, conn.cursor() as cur:
        cur.execute(
            """INSERT INTO workspace_members(id,workspace_id,user_id,role,clerk_organization_id)
                    VALUES (%s,%s,'revocable','member',%s)""",
            (str(uuid4()), WORKSPACE, ORG),
        )
        conn.commit()
        assert (
            await client.get(PATH, params={"workspace_id": WORKSPACE}, headers=headers)
        ).status_code == 200
        cur.execute("DELETE FROM workspace_members WHERE user_id='revocable'")
        cur.execute("REVOKE SELECT ON analyses FROM plotlot_app")
        conn.commit()
        try:
            result = await client.get(PATH, params={"workspace_id": WORKSPACE}, headers=headers)
            assert result.status_code == 403
        finally:
            cur.execute("GRANT SELECT ON analyses TO plotlot_app")
            conn.commit()


async def test_admission_locks_grant_and_does_not_elevate_viewer(
    sign: Sign, migrated: OwnedDatabase
) -> None:
    verified = auth._configured_verifier().verify(sign({}))
    request = Request({"type": "http", "query_string": f"workspace_id={WORKSPACE}".encode()})
    async with admit_workspace(request, verified, Capability.VIEW_ANALYSIS) as admission:
        backend = await admission.session.scalar(text("SELECT pg_backend_pid()"))
        engine = db._engine
        assert admission.actor.capabilities == {Capability.VIEW_ANALYSIS}
        assert (await admission.session.scalars(text("SELECT id FROM analyses"))).all() == [
            ANALYSIS
        ]
        with closing(psycopg2.connect(migrated.admin_url)) as conn, conn.cursor() as cur:
            cur.execute("SET LOCAL lock_timeout='150ms'")
            with pytest.raises(psycopg2.errors.LockNotAvailable):
                cur.execute(
                    "UPDATE workspace_members SET role='owner' WHERE user_id='user_verified'"
                )
    assert current_tenant_id() is None
    async with engine.connect() as reused:
        assert await reused.scalar(text("SELECT pg_backend_pid()")) == backend
        assert (await reused.execute(text("SELECT id FROM analyses"))).all() == []
    with pytest.raises(HTTPException) as denied:
        async with admit_workspace(request, verified, Capability.MANAGE_WORKSPACE):
            pytest.fail("Persisted viewer was allowed to manage the workspace")
    assert denied.value.status_code == 403


async def test_router_without_admission_cannot_list_analyses() -> None:
    isolated = FastAPI()
    isolated.include_router(router)
    async with AsyncClient(transport=ASGITransport(app=isolated), base_url="http://test") as client:
        result = await client.get(PATH, params={"workspace_id": WORKSPACE})
    assert result.status_code == 403


async def test_unconfigured_auth_refuses_signed_token_without_fetching_keys(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    def forbid_fetch(url: str) -> Never:
        pytest.fail(f"Unexpected JWKS fetch for unconfigured verifier: {url!r}")

    key, _ = _key_pair("offline")
    token = _token(key, "offline", now=datetime.now(UTC))
    verifier = auth.ClerkJWTVerifier(
        jwks_url="",
        issuer="",
        audience="",
        authorized_parties=frozenset(),
        revoked_token_ids=frozenset(),
        fetch_jwks=forbid_fetch,
    )
    monkeypatch.setattr(settings, "auth_enabled", False)
    monkeypatch.setattr(auth, "_configured_verifier", lambda: verifier)
    response = await client.get(
        PATH, params={"workspace_id": WORKSPACE}, headers={"Authorization": f"Bearer {token}"}
    )
    assert response.status_code == 401
