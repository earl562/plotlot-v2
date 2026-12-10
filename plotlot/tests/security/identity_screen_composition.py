"""Explicit two-owned-cluster integration entry; run via byright pnpm verify:host-engine."""

from contextlib import closing
from datetime import UTC, datetime
from hashlib import sha256
import json
import os
import subprocess
import sys
from unittest.mock import patch
from urllib.parse import urlsplit
from uuid import uuid4

import anyio
import psycopg2
import pytest
from httpx import ASGITransport, AsyncClient
from tests.security.owned_workspace_postgres import OwnedDatabase, ROOT
from tests.security.test_clerk_auth import _key_pair, _token, _verifier
from tests.security.test_workspace_admission import ORG, WORKSPACE, Sign
from tests.security.test_deal_decision_revisions import assert_scoped_decision

from plotlot.api import auth
from plotlot.api.main import app


async def test_host_persists_real_node_result_and_fresh_process_reads_it(
    analysis: str,
    migrated: OwnedDatabase,
    sign: Sign,
    client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Launcher created a distinct, fingerprint-verified, disposable R6 DB with this restricted role.
    dsn = os.environ["BYRIGHT_ENGINE_DATABASE_URL"]
    target = urlsplit(dsn)
    if not (
        target.hostname == "127.0.0.1"
        and target.port not in {None, 55432}
        and target.path == "/byright_verify"
        and target.username == "r8_host_engine"
        and not target.query
        and target.port != urlsplit(migrated.app_url).port
        and os.environ.get("BYRIGHT_PBC_PARCEL_LIVE") == "0"
    ):
        pytest.fail("Refusing non-isolated or live R6 configuration")
    key, jwk = _key_pair("composition")
    verifier = _verifier(lambda _: {"keys": [jwk]})
    monkeypatch.setattr(auth, "_configured_verifier", lambda: verifier)
    signed = _token(
        key, "composition", now=datetime.now(UTC), claims={"sub": analysis, "org_id": ORG}
    )
    path = f"/api/v1/analyses/{analysis}/identity-screen"
    params = {"workspace_id": WORKSPACE}
    body = {"idempotency_key": str(uuid4()), "expected_revision": 0}
    headers = {"Authorization": f"Bearer {signed}"}
    response = await client.post(path, headers=headers, params=params, json=body)
    assert response.status_code == 200, response.text
    saved = response.json()
    assert (
        saved["state"],
        saved["revision"],
        saved["code"],
        saved["pricing_status"],
        saved["release_status"],
    ) == ("recorded", 1, "identity-unavailable", "unpriced", "blocked")
    assert saved["analysis_id"] == analysis
    # Fresh interpreter and FastAPI app, new DB pools, and each call launches a new actual Node child.
    env = {
        k: os.environ[k]
        for k in (
            "HOME",
            "PATH",
            "MLFLOW_TRACKING_URI",
            "PLOTLOT_ENVIRONMENT",
            "PLOTLOT_BYRIGHT_LOCAL_RUNNER",
            "BYRIGHT_ENGINE_DATABASE_URL",
            "BYRIGHT_PBC_PARCEL_LIVE",
        )
    }
    env.update(DATABASE_URL=migrated.app_url, AUTH_ENABLED="true")
    restart = subprocess.run(
        [sys.executable, "-m", "tests.security.identity_screen_composition"],
        cwd=ROOT,
        env=env,
        input=json.dumps([jwk, signed, path, params, body, saved]),
        text=True,
        capture_output=True,
        timeout=75,
        check=False,
    )
    assert restart.returncode == 0, "Fresh-interpreter replay/read failed"
    with closing(psycopg2.connect(dsn)) as conn, conn.cursor() as cur:
        cur.execute("SET LOCAL ROLE byright_engine")
        cur.execute(
            "SELECT set_config('app.tenant_id',%s,true),set_config('app.workspace_id',%s,true)",
            ("tenant_" + sha256(ORG.encode()).hexdigest(), "workspace_" + WORKSPACE),
        )
        cur.execute(
            """SELECT revision,payload_sha256,screen->>'code',screen->>'pricingStatus',
                    parcel_attempt->>'mode',parcel_attempt->>'outcome' FROM byright.engine_revisions
                    WHERE analysis_id=%s AND run_id=%s""",
            ("analysis_" + analysis, saved["run_id"]),
        )
        assert cur.fetchall() == [
            (
                1,
                saved["payload_sha256"],
                "identity-unavailable",
                "unpriced",
                "disabled",
                "not-attempted",
            )
        ]

    def current_sign(claims):
        return _token(key, "composition", now=datetime.now(UTC), claims={"org_id": ORG, **claims})

    async def restart_decision(path, params, headers, expected):
        verified = subprocess.run(
            [sys.executable, "-m", "tests.security.identity_screen_composition"],
            cwd=ROOT,
            env=env,
            input=json.dumps([jwk, signed, path, params, None, expected]),
            text=True,
            capture_output=True,
            timeout=75,
            check=False,
        )
        assert verified.returncode == 0, "Fresh-interpreter private decision read failed"

    # Same real immutable R8 run; the only sales and approval rights in this cluster are
    # explicitly synthetic. No provider, vendor appraisal, or external release is involved.
    await assert_scoped_decision(
        client,
        migrated,
        analysis,
        saved["run_id"],
        saved["payload_sha256"],
        current_sign,
        headers,
        restart=restart_decision,
    )


async def _refresh() -> None:
    jwk, token, path, params, body, expected = json.load(sys.stdin)
    with patch.object(
        auth, "_configured_verifier", return_value=_verifier(lambda _: {"keys": [jwk]})
    ):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            headers = {"Authorization": f"Bearer {token}"}
            refreshed = await client.get(path, headers=headers, params=params)
            if body is None:
                assert refreshed.status_code == 200 and refreshed.json() == expected
                return
            retried = await client.post(path, headers=headers, params=params, json=body)
            assert refreshed.status_code == retried.status_code == 200
            assert refreshed.json() == retried.json() == expected


if __name__ == "__main__":
    anyio.run(_refresh)
