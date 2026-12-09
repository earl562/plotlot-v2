"""Redaction and actual boundary correlation on the authenticated PlotLot screen route."""

from contextlib import closing
from io import StringIO
import json
import logging
from pathlib import Path
import shutil
from uuid import UUID, uuid4

import psycopg2
import pytest
from httpx import AsyncClient
from tests.security.owned_workspace_postgres import OwnedDatabase
from tests.security.test_workspace_admission import WORKSPACE, Sign

from plotlot.api import identity_runner
from plotlot.observability.logging import JSONFormatter


async def test_same_signed_route_links_healthy_and_failed_attempts_without_leaking_inputs(
    analysis: str,
    migrated: OwnedDatabase,
    sign: Sign,
    client: AsyncClient,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    canary = "Synthetic.Private.Correlation"
    parcel = "99999999999999999"
    with closing(psycopg2.connect(migrated.admin_url)) as conn, conn, conn.cursor() as cur:
        cur.execute(
            """UPDATE sites SET address=%s WHERE id=(SELECT site_id FROM analyses WHERE id=%s)""",
            (canary + "-street", analysis),
        )
    secret = "postgresql://fixture:" + canary + "@127.0.0.1:1/isolated"
    node = shutil.which("node")
    assert node
    module = tmp_path / "bounded.cjs"
    monkeypatch.setattr(identity_runner, "MODULE", module)
    monkeypatch.setattr(
        identity_runner.LocalRunner,
        "configured",
        staticmethod(lambda: identity_runner.LocalRunner(Path(node), secret, False)),
    )
    valid = {
        "ok": True,
        "revision": 1,
        "payloadSha256": "a" * 64,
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
    module.write_text(
        """let s='';process.stdin.on('data',b=>s+=b);process.stdin.on('end',()=>{
      const f=JSON.parse(s);process.stderr.write(s+process.env.BYRIGHT_ENGINE_DATABASE_URL);
      if(f.op==='execute'){console.log(%s)} else {console.log('bad-'+%s)} });"""
        % (json.dumps(json.dumps(valid)), json.dumps(canary))
    )
    stream = StringIO()
    sink = logging.StreamHandler(stream)
    sink.setFormatter(JSONFormatter())
    logger = logging.getLogger("plotlot")
    old = logger.level
    logger.setLevel(logging.INFO)
    logger.addHandler(sink)
    try:
        token = sign({"sub": analysis, "jti": canary})
        remote = {"authorization": "Bearer " + token, "x-request-id": canary + "-header"}
        path = f"/api/v1/analyses/{analysis}/identity-screen"
        opts = {"params": {"workspace_id": WORKSPACE}, "headers": remote}
        healthy = await client.post(
            path, **opts, json={"idempotency_key": str(uuid4()), "expected_revision": 0}
        )
        failed = await client.get(path, **opts)
        assert (healthy.status_code, failed.status_code) == (200, 202)
        ids = [r.headers["x-request-id"] for r in (healthy, failed)]
        assert len(set(ids)) == 2 and all(UUID(cid).version == 4 for cid in ids)
        records = [json.loads(line) for line in stream.getvalue().splitlines()]
        attempts = [r for r in records if r["message"] == "identity.runner.attempt"]
        assert [r["correlation_id"] for r in attempts] == ids
        assert [(r["operation"], r["outcome"], r["reason"]) for r in attempts] == [
            ("execute", "recorded", "identity-unavailable"),
            ("read", "failed", "invalid-frame"),
        ]
        assert all(
            r["run_id"] == healthy.json()["run_id"]
            and type(r["duration_ms"]) is int
            and r["duration_ms"] >= 0
            for r in attempts
        )
        assert all(
            set(r)
            == {
                "timestamp",
                "level",
                "logger",
                "message",
                "correlation_id",
                "run_id",
                "operation",
                "outcome",
                "reason",
                "duration_ms",
            }
            for r in attempts
        )
        for forbidden in (
            canary,
            parcel,
            secret,
            token,
            WORKSPACE,
            analysis,
            valid["payloadSha256"],
        ):
            assert forbidden not in stream.getvalue()
        # Optional -s capture includes only post-assertion allowlisted synthetic events.
        for event in attempts:
            print("Verified identity runner event:", json.dumps(event, sort_keys=True))
    finally:
        logger.removeHandler(sink)
        logger.setLevel(old)


def test_generic_structured_extras_do_not_admit_caller_text():
    record = logging.makeLogRecord(
        {
            "msg": "constant event",
            "levelname": "INFO",
            **{
                k: "PII-CANARY"
                for k in (
                    "address",
                    "county",
                    "municipality",
                    "step",
                    "duration_ms",
                    "run_id",
                    "reason",
                )
            },
        }
    )
    assert "PII-CANARY" not in JSONFormatter().format(record)
