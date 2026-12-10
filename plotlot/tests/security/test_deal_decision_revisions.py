"""Successor admission is never a legacy-anonymous or caller-authoritative endpoint."""

from contextlib import closing
from hashlib import sha256
import json
import subprocess
import shutil
import os
import sys
from pathlib import Path
from uuid import uuid4

import pytest
import psycopg2
from httpx import AsyncClient
from tests.security.owned_workspace_postgres import OwnedDatabase
from tests.security.owned_workspace_postgres import owned_postgres, ROOT
from tests.security.test_workspace_admission import ORG, WORKSPACE, SIBLING, Sign

from plotlot.config import settings
from plotlot.api.identity_runner import LocalRunner, StoredScreen, RunnerFailure
from plotlot.api.decision_command import decision_digest, decode_decision
from plotlot.api.decision_runner import bounded_bytes, invoke_decision
from fastapi import HTTPException


async def test_disabled_legacy_auth_cannot_open_decision_routes(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "auth_enabled", False)
    path = f"/api/v1/analyses/{uuid4()}/deal-decisions"
    for method, suffix in [("GET", ""), ("POST", ""), ("POST", "/approval")]:
        response = await client.request(
            method, path + suffix, params={"workspace_id": str(uuid4())}
        )
        assert response.status_code == 401, (method, suffix, response.text)


def _digest(value) -> str:
    return sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


ROOT_HASH = sha256(b"recorded R8 fixture payload").hexdigest()


def _store_authority(database, analysis, run, root_hash, *, workspace: str, organization: str):
    tenant = "tenant_" + sha256(organization.encode()).hexdigest()
    docs = {}

    def put(value):
        digest = _digest(value)
        docs[digest] = value
        return digest

    scope = {
        "tenantId": tenant,
        "workspaceId": "workspace_" + workspace,
        "analysisId": "analysis_" + analysis,
        "runId": run,
        "parentSha256": root_hash,
    }
    # The public, explicitly synthetic adapter corpus is shared with the independently
    # hand-calculated ByRight oracle. No environment snapshots or secret paths are read.
    repo = Path(__file__).resolve().parents[3]
    js = """import {syntheticDealScenario} from './byright/packages/workflows/tests/synthetic-deal-decision.ts';
        const {records,citations,proposal}=syntheticDealScenario('valid');
        process.stdout.write(JSON.stringify({records,citations,proposal}));"""
    fixture = json.loads(
        subprocess.run(
            [shutil.which("node"), "--input-type=module", "-e", js],
            cwd=repo,
            env={},
            check=True,
            capture_output=True,
            text=True,
            timeout=10,
        ).stdout
    )
    for r in fixture["records"]:
        assert put(r["payload"]) == r["sha256"]
    for cit in fixture["citations"]:
        docs.setdefault(cit["sha256"], None)
    proposal = {**fixture["proposal"], "scope": scope}
    packet = put(proposal)
    jurisdiction = docs[proposal["programRef"]]["jurisdictionRef"]
    with closing(psycopg2.connect(database.admin_url)) as conn, conn, conn.cursor() as cur:
        for digest, doc in docs.items():
            snap = str(uuid4())
            cur.execute(
                """INSERT INTO plotlot.raw_snapshots(tenant_id,snapshot_id,object_key,content_sha256,
                byte_length,source_uri,fetched_at,encryption_algorithm,encryption_key_id,retain_until,object_version_id)
                VALUES (%s,%s,%s,%s,1,'urn:offline',now(),'fixture','fixture',now()+interval '1 day','v1')""",
                (workspace, snap, snap, digest),
            )
            cur.execute(
                """INSERT INTO plotlot.deal_records
                (workspace_id,analysis_id,tenant_id,engine_run_id,root_sha,sha,payload,snapshot_id,snapshot_sha,
                 snapshot_version,rights_ref,purpose,valid_from,valid_until)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,'v1',%s,'internal-comp-review',now()-interval '1 day',now()+interval '1 day')""",
                (
                    workspace,
                    analysis,
                    tenant,
                    run.removeprefix("engrun_"),
                    root_hash,
                    digest,
                    json.dumps(doc) if doc is not None else None,
                    snap,
                    digest,
                    sha256(b"permitted internal only").hexdigest(),
                ),
            )
        for cit in fixture["citations"]:
            cur.execute(
                """INSERT INTO plotlot.deal_citations(workspace_id,analysis_id,tenant_id,engine_run_id,
                root_sha,record_sha,source_sha,purpose,effective_on,as_of,rights_sha,provenance_root,valid_from,valid_until)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,now()-interval '1 day',now()+interval '1 day')""",
                (
                    workspace,
                    analysis,
                    tenant,
                    run.removeprefix("engrun_"),
                    root_hash,
                    cit["recordSha256"],
                    cit["sha256"],
                    cit["purpose"],
                    cit["effectiveOn"],
                    cit["asOf"],
                    cit["rightsRef"],
                    cit["provenanceRoot"],
                ),
            )
    return packet, jurisdiction


async def test_exact_parent_cas_retry_and_revoked_transitive_rights(
    analysis: str,
    sign: Sign,
    client: AsyncClient,
    migrated: OwnedDatabase,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Substitute only the restricted engine transport; authorization and storage are real.
    available = False

    class Boundary:
        async def invoke(self, wire):
            nonlocal available
            op = json.loads(wire)["op"]
            if op == "execute" or not available:
                return RunnerFailure(ok=False, code="engine-unavailable")
            return StoredScreen.model_validate(
                {
                    "ok": True,
                    "revision": 1,
                    "payloadSha256": ROOT_HASH,
                    "screen": {
                        "executionScope": "candidate-screen-only",
                        "legalCapacityStatus": "not-adjudicated",
                        "trace": ["identity"],
                        "stages": {
                            s: ("blocked" if s == "identity" else "not-started")
                            for s in (
                                "identity",
                                "localTruth",
                                "legalCapacity",
                                "developmentPrograms",
                                "marketEvidence",
                                "underwriting",
                                "review",
                            )
                        },
                        "candidateCounts": {"land": 0, "finished-sale": 0},
                        "salesAttempts": [],
                        "code": "identity-unavailable",
                        "pricingStatus": "unpriced",
                        "releaseStatus": "blocked",
                        "decision": "review",
                        "verifiedCompCount": 0,
                    },
                }
            )

    monkeypatch.setattr(LocalRunner, "configured", staticmethod(Boundary))
    monkeypatch.setenv("PLOTLOT_BYRIGHT_LOCAL_RUNNER", "1")
    headers = {"Authorization": "Bearer " + sign({"sub": analysis})}
    params = {"workspace_id": WORKSPACE}
    base = f"/api/v1/analyses/{analysis}"
    path = base + "/deal-decisions"
    initial = await client.post(
        base + "/identity-screen",
        params=params,
        headers=headers,
        json={"expected_revision": 0, "idempotency_key": str(uuid4())},
    )
    assert initial.status_code == 202, initial.text
    run = initial.json()["run_id"]
    assert (
        await client.post(
            path,
            params=params,
            headers=headers,
            json={
                "idempotency_key": str(uuid4()),
                "expected_revision": 1,
                "expected_parent_sha256": ROOT_HASH,
                "packet_sha256": "1" * 64,
            },
        )
    ).status_code == 503
    available = True
    await assert_scoped_decision(client, migrated, analysis, run, ROOT_HASH, sign, headers)


async def assert_scoped_decision(
    client, migrated, analysis, run, root_hash, sign, headers, *, restart=None
):
    params = {"workspace_id": WORKSPACE}
    path = f"/api/v1/analyses/{analysis}/deal-decisions"
    packet, jurisdiction = _store_authority(
        migrated, analysis, run, root_hash, workspace=WORKSPACE, organization=ORG
    )
    action = {
        "expected_revision": 1,
        "expected_parent_sha256": root_hash,
        "packet_sha256": packet,
        "idempotency_key": str(uuid4()),
    }

    async def post(body, endpoint=path, header=headers):
        return await client.post(endpoint, headers=header, params=params, json=body)

    assert (await post({**action, "verified": True})).status_code == 422
    assert (await post({**action, "expected_parent_sha256": "0" * 64})).status_code == 409
    saved = await post(action)
    assert saved.status_code == 200, saved.text
    result = saved.json()
    assert result == {
        "analysis_id": analysis,
        "run_id": run,
        "revision": 2,
        "revision_sha256": result["revision_sha256"],
        "parent_sha256": root_hash,
        "packet_sha256": packet,
        "stage": "packet-recorded",
        "release_status": "blocked",
    }
    assert (await post(action)).json() == result
    assert (await post({**action, "idempotency_key": str(uuid4())})).status_code == 409
    assert (
        await client.get(path, headers=headers, params={"workspace_id": SIBLING})
    ).status_code == 403
    reviewer = str(uuid4())
    review_headers = {"Authorization": "Bearer " + sign({"sub": reviewer})}
    approval = {
        **action,
        "idempotency_key": str(uuid4()),
        "expected_revision": 2,
        "expected_parent_sha256": result["revision_sha256"],
    }

    def sql(statement, args):
        with closing(psycopg2.connect(migrated.admin_url)) as conn, conn, conn.cursor() as cur:
            cur.execute(statement, args)

    sql(
        "INSERT INTO workspace_members(id,workspace_id,user_id,role,clerk_organization_id) VALUES(%s,%s,%s,'reviewer',%s)",
        (str(uuid4()), WORKSPACE, reviewer, ORG),
    )
    assert (await post(approval, path + "/approval", review_headers)).status_code == 403
    qual = str(uuid4())
    sql(
        """INSERT INTO plotlot.deal_qualifications(workspace_id,analysis_id,tenant_id,engine_run_id,root_sha,
        qualification_id,user_id,clerk_org,credential_ref,purpose,valid_from,valid_until) VALUES
        (%s,%s,%s,%s,%s,%s,%s,%s,'test-only','exhaustive-comp-review',now()-interval '1 day',now()+interval '1 day')""",
        (
            WORKSPACE,
            analysis,
            "tenant_" + sha256(ORG.encode()).hexdigest(),
            run.removeprefix("engrun_"),
            root_hash,
            qual,
            reviewer,
            ORG,
        ),
    )
    approved = await post(approval, path + "/approval", review_headers)
    assert approved.status_code == 200, approved.text
    assert (
        approved.json()["revision"] == 3
        and approved.json()["parent_sha256"] == result["revision_sha256"]
    )
    assert (
        approved.json()["stage"] == "packet-approved"
        and approved.json()["release_status"] == "blocked"
    )
    with closing(psycopg2.connect(migrated.admin_url)) as conn, conn.cursor() as cur:
        cur.execute(
            """SELECT internal_output,output_sha FROM plotlot.deal_revisions
            WHERE workspace_id=%s AND analysis_id=%s AND revision=3""",
            (WORKSPACE, analysis),
        )
        memo, seal = cur.fetchone()
        assert _digest(memo) == seal
        assert memo["lanes"]["land"]["range"] == [12600000, 13200000, 13800000]
        assert memo["economics"]["residual"] == [19000000, 20000000, 21000000]
        assert memo["economics"]["maximum"] == [19000000, 19500000, 19500000]
        assert memo["releaseStatus"] == "blocked" and memo["recommendedOffer"] is None
        assert "economics" not in approved.json()
    assert (await post(approval, path + "/approval", review_headers)).json() == approved.json()
    assert (await client.get(path, params=params, headers=headers)).json() == approved.json()
    if restart is not None:
        await restart(path, params, headers, approved.json())
    sql(
        "UPDATE plotlot.deal_qualifications SET revoked_at=now() WHERE qualification_id=%s", (qual,)
    )
    assert (await client.get(path, params=params, headers=headers)).status_code == 403
    assert (await post(approval, path + "/approval", review_headers)).status_code == 403
    sql(
        "UPDATE plotlot.deal_records SET revoked_at=now() WHERE analysis_id=%s AND sha=%s",
        (analysis, jurisdiction),
    )
    assert (await client.get(path, params=params, headers=headers)).status_code == 404
    assert (await post(approval, path + "/approval", review_headers)).status_code == 404


def test_populated_r8_upgrade_has_no_new_authority_or_disclosure() -> None:
    with owned_postgres() as db:
        db.migrate("017_identity_screen_starts")
        workspace, project, site, analysis, engine = (str(uuid4()) for _ in range(5))
        with closing(psycopg2.connect(db.admin_url)) as conn, conn, conn.cursor() as cur:
            cur.execute("INSERT INTO workspaces(id,name) VALUES(%s,'fixture')", (workspace,))
            cur.execute(
                "INSERT INTO projects(id,workspace_id,name) VALUES(%s,%s,'fixture')",
                (project, workspace),
            )
            cur.execute(
                "INSERT INTO sites(id,workspace_id,project_id,address) VALUES(%s,%s,%s,'fixture')",
                (site, workspace, project),
            )
            cur.execute(
                "INSERT INTO analyses(id,workspace_id,project_id,site_id,name,skill_name) VALUES(%s,%s,%s,%s,'fixture','fixture')",
                (analysis, workspace, project, site),
            )
            cur.execute(
                """INSERT INTO plotlot.identity_screen_starts VALUES
                (%s,%s,%s,%s,'tenant_fixture','actor','ref',%s,%s,%s,%s,%s,%s,now())""",
                (
                    workspace,
                    analysis,
                    project,
                    site,
                    str(uuid4()),
                    ROOT_HASH,
                    ROOT_HASH,
                    str(uuid4()),
                    str(uuid4()),
                    engine,
                ),
            )
        db.migrate("018_deal_decision_revisions")
        with closing(psycopg2.connect(db.app_url)) as conn, conn, conn.cursor() as cur:
            cur.execute("SELECT set_config('app.tenant_id',%s,true)", (workspace,))
            cur.execute("SELECT engine_run_id::text FROM plotlot.identity_screen_starts")
            assert cur.fetchall() == [(engine,)]
            cur.execute("SELECT count(*) FROM plotlot.deal_revisions")
            assert cur.fetchone() == (0,)
            for name in ("deal_revisions", "deal_qualifications", "deal_citations", "deal_records"):
                cur.execute(
                    """SELECT relrowsecurity,relforcerowsecurity,
                    has_table_privilege(current_user,oid,'SELECT'),
                    has_table_privilege(current_user,oid,'INSERT'),
                    has_table_privilege(current_user,oid,'UPDATE'),
                    has_table_privilege(current_user,oid,'DELETE'),pg_has_role(relowner,'MEMBER')
                    FROM pg_class WHERE oid=CAST(%s AS regclass)""",
                    ("plotlot." + name,),
                )
                writable = name == "deal_revisions"
                assert cur.fetchone() == (True, True, writable, writable, False, False, False)
            cur.execute("SELECT count(*) FROM plotlot.analysis_revision_heads")
            assert cur.fetchone() == (0,)
        subprocess.run(
            [sys.executable, "-m", "alembic", "downgrade", "017_identity_screen_starts"],
            cwd=ROOT,
            env={
                "PATH": os.environ["PATH"],
                "DATABASE_URL": db.admin_url,
                "MLFLOW_TRACKING_URI": "sqlite:///:memory:",
                "PLOTLOT_ENVIRONMENT": "test",
            },
            check=True,
            timeout=90,
        )
        with closing(psycopg2.connect(db.admin_url)) as conn, conn.cursor() as cur:
            cur.execute(
                "SELECT engine_run_id::text,to_regclass('plotlot.deal_revisions') FROM plotlot.identity_screen_starts"
            )
            assert cur.fetchone() == (engine, None)


def test_canonical_decision_wire_matches_javascript_on_unicode_keys() -> None:
    repo = Path(__file__).resolve().parents[3]
    vector = {"\ue000": "✓", "𐀀": 42, "a": [None, True, 9007199254740991]}
    proof = subprocess.run(
        [
            shutil.which("node"),
            "--input-type=module",
            "-e",
            """import {decisionDigest} from './byright/packages/domain/dist/comp-packet.js';
        let s='';for await(const b of process.stdin)s+=b;console.log(await decisionDigest(JSON.parse(s)))""",
        ],
        input=json.dumps(vector),
        text=True,
        cwd=repo,
        capture_output=True,
        env={},
        check=True,
        timeout=10,
    )
    assert decision_digest(vector) == proof.stdout.strip()
    for bad in (9007199254740992, 1.5, {"bad": chr(0xD800)}):
        with pytest.raises(ValueError):
            decision_digest(bad)
    frame = bytearray(b'{"ok":true,"op":"prepare","output":{},"outputSha256":"x"}\n')
    with pytest.raises(ValueError):
        decode_decision(frame)


def test_private_runner_reproduces_frozen_cross_runtime_receipts_and_rejects_ambiguous_wire():
    from plotlot.api.decision_command import EvaluateResult, PrepareResult

    repo = Path(__file__).resolve().parents[3]
    node = shutil.which("node")
    js = """import {syntheticDealScenario} from './byright/packages/workflows/tests/synthetic-deal-decision.ts';
        const {proposal:packet,records,citations}=syntheticDealScenario('valid');
        process.stdout.write(JSON.stringify({version:'ByRightDealDecisionV1',op:'prepare',
        scope:packet.scope,packet,records,citations,review:null}));"""
    base = json.loads(
        subprocess.run(
            [node, "--input-type=module", "-e", js],
            cwd=repo,
            env={},
            capture_output=True,
            text=True,
            check=True,
            timeout=10,
        ).stdout
    )

    def child(wire: bytes):
        raw = subprocess.run(
            [node, str(repo / "byright/packages/workflows/dist/local-runner.js")],
            cwd=repo,
            env={},
            input=wire,
            capture_output=True,
            check=True,
            timeout=8,
        ).stdout
        return decode_decision(bytearray(raw))

    prepared = child(json.dumps(base).encode())
    assert isinstance(prepared, PrepareResult)
    assert (
        prepared.output.packetSha256
        == "1258489cd05da1b86864fb9fd57e01fe1bc19a452d324bc9adfa44cb06562d03"
    )
    assert (
        prepared.outputSha256 == "25279f5b019f95a6a1fa62ba8243ba35754488e4490b4ad76520ccec7bf00fe8"
    )
    approved = {
        **base,
        "op": "evaluate",
        "review": {
            "scope": base["scope"],
            "packetSha256": prepared.output.packetSha256,
            "approvalId": "approval_1",
            "principalId": "reviewer_1",
            "closures": prepared.output.closures.model_dump(by_alias=True),
        },
    }
    evaluated = child(json.dumps(approved).encode())
    assert isinstance(evaluated, EvaluateResult)
    assert (
        evaluated.outputSha256 == "6d45cd32d63827ecc1f4e4280d70adedd94b5eeb0a650363400313a926e6ca0e"
    )
    tampered = evaluated.model_dump(by_alias=True)
    tampered["output"]["economics"]["maximum"][2] += 1
    tampered["outputSha256"] = decision_digest(tampered["output"])
    with pytest.raises(ValueError):
        decode_decision(bytearray(json.dumps(tampered).encode() + b"\n"))
    for wire in (
        b'{"op":"prepare","op":"evaluate"}',
        json.dumps({**base, "scope": {**base["scope"], "analysisId": "another"}}).encode(),
        json.dumps({**base, "review": approved["review"]}).encode(),
        json.dumps({**base, "citations": [base["citations"][0], base["citations"][0]]}).encode(),
        json.dumps({**base, "records": [{**base["records"][0], "sha256": "0" * 64}]}).encode(),
        b"x" * 65537,
    ):
        assert child(wire).model_dump() == {"ok": False, "code": "invalid-input"}


async def test_decision_process_has_empty_env_and_stops_on_deadline(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from plotlot.api import identity_runner
    from plotlot.api.decision_command import canonical_bytes

    monkeypatch.setenv("PLOTLOT_BYRIGHT_LOCAL_RUNNER", "1")
    for k in ("DATABASE_URL", "BYRIGHT_ENGINE_DATABASE_URL", "SYNTHETIC_HOST_SECRET"):
        monkeypatch.setenv(k, "private-fixture-do-not-disclose")
    fake = tmp_path / "boundary.cjs"
    # Child reveals only a binary observation: absence/presence, not values.
    fake.write_text("""process.stdin.resume();process.stdin.on('end',()=>console.log(JSON.stringify({
        ok:false,code:Object.keys(process.env).some(k=>k!=='__CF_USER_TEXT_ENCODING')
        ?'engine-unavailable':'invalid-input'})));""")
    monkeypatch.setattr(identity_runner, "MODULE", fake)
    with pytest.raises(HTTPException) as e:
        await invoke_decision(canonical_bytes({}))
    assert e.value.status_code == 422
    with pytest.raises(HTTPException) as e:
        await invoke_decision(b"x" * 65537)
    assert e.value.status_code == 422
    fake.write_text("setInterval(()=>{},1000)")
    with pytest.raises(TimeoutError):
        await bounded_bytes(Path(shutil.which("node")), fake, b"{}", {}, 65536, 0.25)
