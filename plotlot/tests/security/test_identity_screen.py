"""Host identity-screen routes exercised through the mounted HTTP app."""

from contextlib import closing
from hashlib import sha256
import json
from uuid import uuid4

import anyio
import psycopg2
import pytest
from httpx import AsyncClient
from tests.security.owned_workspace_postgres import OwnedDatabase
from tests.security.test_workspace_admission import ORG, SIBLING, WORKSPACE, Sign

from plotlot.api.identity_runner import LocalRunner, RunnerFailure
from plotlot.config import settings
from plotlot.protocol.commands import OpportunityCommandV1
from plotlot.protocol.idempotency import command_sha256


@pytest.fixture
def analysis(migrated: OwnedDatabase) -> str:
    project_id, site_id, analysis_id = (str(uuid4()) for _ in range(3))
    with closing(psycopg2.connect(migrated.admin_url)) as conn, conn, conn.cursor() as cur:
        cur.execute(
            "INSERT INTO projects(id,workspace_id,name) VALUES (%s,%s,'screen')",
            (project_id, WORKSPACE),
        )
        cur.execute(
            """INSERT INTO sites(id,workspace_id,project_id,address,parcel_id,facts_json)
            VALUES (%s,%s,%s,'101 Synthetic Way','99999999999999999',
              '{"county":"palm-beach","municipality":"West Palm Beach"}')""",
            (site_id, WORKSPACE, project_id),
        )
        cur.execute(
            """INSERT INTO analyses(id,workspace_id,project_id,site_id,name,skill_name,metadata_json)
            VALUES (%s,%s,%s,%s,'Synthetic screen','identity',
            '{"development_program_id":"synthetic-plan","acquisition_profile":
            {"buyer_kind":"private-investor","strategy":"hold","target_margin_basis_points":1200}}')""",
            (analysis_id, WORKSPACE, project_id, site_id),
        )
        cur.execute(
            """INSERT INTO workspace_members(id,workspace_id,user_id,role,clerk_organization_id)
            VALUES (%s,%s,%s,'analyst',%s)""",
            (str(uuid4()), WORKSPACE, analysis_id, ORG),
        )
    return analysis_id


async def test_initial_screen_never_uses_anonymous_legacy_mode(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "auth_enabled", False)
    result = await client.post(
        f"/api/v1/analyses/{uuid4()}/identity-screen",
        params={"workspace_id": str(uuid4())},
        json={"idempotency_key": str(uuid4()), "expected_revision": 0},
    )
    assert result.status_code == 401, result.text


async def test_existing_analysis_without_engine_does_not_reserve(
    analysis: str, sign: Sign, client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("PLOTLOT_BYRIGHT_LOCAL_RUNNER", raising=False)
    path = f"/api/v1/analyses/{analysis}/identity-screen"
    headers = {"Authorization": f"Bearer {sign({'sub': analysis})}"}
    params = {"workspace_id": WORKSPACE}
    result = await client.post(
        path,
        headers=headers,
        params=params,
        json={"idempotency_key": str(uuid4()), "expected_revision": 0},
    )
    assert result.status_code == 503, result.text
    assert (await client.get(path, headers=headers, params=params)).status_code == 404


async def test_interrupted_dispatch_concurrent_retries_and_revocation(
    analysis: str,
    sign: Sign,
    migrated: OwnedDatabase,
    client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    path = f"/api/v1/analyses/{analysis}/identity-screen"
    params = {"workspace_id": WORKSPACE}
    key = str(uuid4())
    body = {"idempotency_key": key, "expected_revision": 0}
    bearer = sign({"sub": analysis, "jti": "first-session"})
    headers = {"Authorization": f"Bearer {bearer}"}
    rotated = {"Authorization": f"Bearer {sign({'sub': analysis, 'jti': 'new-session'})}"}
    dispatched, release = anyio.Event(), anyio.Event()
    executions: list[OpportunityCommandV1] = []
    reads: list[str] = []
    first_receipts: list[str] = []

    class Interrupted:
        async def invoke(self, wire: bytes) -> RunnerFailure:
            invocation = json.loads(wire)
            if invocation["op"] == "read":
                reads.append(invocation["scope"]["runId"])
                return RunnerFailure(ok=False, code="not-found")
            executions.append(OpportunityCommandV1.model_validate(invocation["command"]))
            dispatched.set()
            await release.wait()
            return RunnerFailure(ok=False, code="engine-unavailable")

    monkeypatch.setattr(LocalRunner, "configured", staticmethod(Interrupted))

    async def start() -> None:
        result = await client.post(path, headers=headers, params=params, json=body)
        assert result.status_code == 202, result.text
        assert result.json()["state"] == "dispatch-uncertain"
        first_receipts.append(result.json()["run_id"])

    with anyio.fail_after(15):
        async with anyio.create_task_group() as tasks:
            tasks.start_soon(start)
            await dispatched.wait()
            # Verify independently committed reservation AND unlocked membership before I/O returns.
            with closing(psycopg2.connect(migrated.admin_url)) as conn, conn.cursor() as cur:
                cur.execute(
                    "SELECT role FROM workspace_members WHERE user_id=%s FOR UPDATE NOWAIT",
                    (analysis,),
                )
                assert cur.fetchone() == ("analyst",)
                cur.execute(
                    """SELECT engine_run_id::text,host_run_id::text,request_id::text,
                                tenant_id,token_reference,request_sha256
                                FROM plotlot.identity_screen_starts WHERE analysis_id=%s""",
                    (analysis,),
                )
                engine, host, request, tenant, reference, digest = cur.fetchone()
            assert len({engine, host, request}) == 3
            (command,) = executions
            assert command.host.host_run_id == "hostrun_" + host
            assert command.host.request_id == "request_" + request
            assert command.host.workspace_id == "workspace_" + WORKSPACE
            assert command.host.tenant_id == tenant == "tenant_" + sha256(ORG.encode()).hexdigest()
            assert (
                command.actor.token_id
                == reference
                == "token_" + sha256(b"first-session").hexdigest()
            )
            assert command.host.request_sha256 == digest == command_sha256(command)
            assert command.actor.role == "analyst"
            assert command.opportunity.parcel_id == "99999999999999999"
            assert command.requested_fact_families == ("property-identity",)
            assert command.acquisition_profile.target_margin_basis_points == 1200
            retry = await client.post(path, headers=rotated, params=params, json=body)
            assert retry.status_code == 202, retry.text
            assert retry.json()["run_id"] == "engrun_" + engine
            release.set()
    assert first_receipts == reads == ["engrun_" + engine]
    for intent in [{**body, "expected_revision": 1}, {**body, "idempotency_key": str(uuid4())}]:
        assert (
            await client.post(path, headers=headers, params=params, json=intent)
        ).status_code == 409
    with closing(psycopg2.connect(migrated.admin_url)) as conn, conn.cursor() as cur:
        cur.execute(
            "UPDATE sites SET address='909 Changed Way' WHERE id=(SELECT site_id FROM analyses WHERE id=%s)",
            (analysis,),
        )
        conn.commit()
        assert (
            await client.post(path, headers=rotated, params=params, json=body)
        ).status_code == 409
        result = await client.get(path, headers=rotated, params=params)
        assert result.status_code == 202
        assert result.json()["run_id"] == "engrun_" + engine
        cur.execute(
            "UPDATE sites SET workspace_id=%s WHERE id=(SELECT site_id FROM analyses WHERE id=%s)",
            (SIBLING, analysis),
        )
        conn.commit()
        assert (await client.get(path, headers=rotated, params=params)).status_code == 404
        cur.execute("DELETE FROM workspace_members WHERE user_id=%s", (analysis,))
        conn.commit()
        assert (await client.get(path, headers=headers, params=params)).status_code == 403
        assert (
            await client.post(path, headers=headers, params=params, json=body)
        ).status_code == 403
    assert len(executions) == 1
    assert reads == ["engrun_" + engine] * 2


async def test_denials_do_not_enter_runner_or_reserve(
    analysis: str,
    sign: Sign,
    migrated: OwnedDatabase,
    client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    path = f"/api/v1/analyses/{analysis}/identity-screen"
    body = {"idempotency_key": str(uuid4()), "expected_revision": 0}

    def unexpected():
        pytest.fail("Denied input reached runner configuration")

    monkeypatch.setattr(LocalRunner, "configured", staticmethod(unexpected))
    params = {"workspace_id": WORKSPACE}
    headers = {"Authorization": f"Bearer {sign({'sub': analysis})}"}
    viewer = {"Authorization": f"Bearer {sign({})}"}
    sibling = {"Authorization": f"Bearer {sign({'sub': 'other_member'})}"}
    assert (await client.post(path, headers=viewer, params=params, json=body)).status_code == 403
    assert (
        await client.get(path, headers=sibling, params={"workspace_id": SIBLING})
    ).status_code == 404
    assert (
        await client.get(path, headers=headers, params={"workspace_id": SIBLING})
    ).status_code == 403
    for field in ["actor", "host", "address", "evidence", "provider_status", "command"]:
        r = await client.post(path, headers=headers, params=params, json={**body, field: "forged"})
        assert r.status_code == 422, (field, r.text)
    assert (
        await client.post(path, headers=headers, params={**params, "role": "owner"}, json=body)
    ).status_code == 422
    with closing(psycopg2.connect(migrated.admin_url)) as conn, conn.cursor() as cur:
        for facts in [
            {},
            {"county": "palm-beach", "city": "A", "municipality": "B"},
            {"county": "san-diego", "municipality": "San Diego"},
        ]:
            cur.execute(
                "UPDATE sites SET facts_json=%s WHERE id=(SELECT site_id FROM analyses WHERE id=%s)",
                (json.dumps(facts), analysis),
            )
            conn.commit()
            assert (
                await client.post(path, headers=headers, params=params, json=body)
            ).status_code == 422
        cur.execute(
            "UPDATE sites SET facts_json=%s WHERE id=(SELECT site_id FROM analyses WHERE id=%s)",
            ('{"county":"mecklenburg","city":"Charlotte"}', analysis),
        )
        cur.execute("UPDATE analyses SET metadata_json='{}' WHERE id=%s", (analysis,))
        conn.commit()
        assert (
            await client.post(path, headers=headers, params=params, json=body)
        ).status_code == 422
        cur.execute(
            "UPDATE sites SET workspace_id=%s WHERE id=(SELECT site_id FROM analyses WHERE id=%s)",
            (SIBLING, analysis),
        )
        conn.commit()
        assert (
            await client.post(path, headers=headers, params=params, json=body)
        ).status_code == 404
        cur.execute(
            "SELECT count(*) FROM plotlot.identity_screen_starts WHERE analysis_id=%s", (analysis,)
        )
        assert cur.fetchone() == (0,)
