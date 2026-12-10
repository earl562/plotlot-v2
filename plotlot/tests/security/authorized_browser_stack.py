"""Actual browser → Next → signed host → Node/R6, then recover after host restart.

Run via `pnpm verify:authorized-journey` from byright/. No external service or supplied
production database. Browser output can include test credentials on failure: emit only
validated receipt fields and bounded phase diagnostics, never upstream logs.
"""

from collections.abc import Iterator
from contextlib import closing, contextmanager
import os
import json
from hashlib import sha256
import psycopg2
import re
from pathlib import Path
import socket
import subprocess
import sys
from uuid import UUID
import time

import httpx
from tests.security.authorized_browser_fixture import (
    ANALYSIS,
    WORKSPACE,
    ORG,
    BrowserReceipt,
    seed_map_subject,
    StartedReceipt,
    assert_durable,
    seed_owned_workspace,
)
from tests.security.owned_workspace_postgres import ROOT, OwnedDatabase, owned_postgres

FRONTEND = ROOT / "frontend"


def browser_phase(output: str) -> str:
    # Never echo subprocess text: assertion diagnostics can contain credentials.
    allowed = {
        "navigate",
        "write",
        "validate-receipt",
        "read-response-body",
        "check-response-length",
        "check-response-type",
        "decode-response-json",
        "compare-reloaded-receipt",
        "request-failed",
        "driver-body-unavailable",
        "check-receipt-schema",
        "reload",
        "viewer",
        "viewer-permissions-confirmed",
        "viewer-receipt-confirmed",
        "tenant-switch",
    }
    for line in reversed(output.splitlines()):
        marker = line.strip().removeprefix("journey-phase:")
        if line.strip().startswith("journey-phase:") and marker in allowed:
            return marker
    return "unreported"


@contextmanager
def process(
    args: list[str],
    cwd: Path,
    env: dict[str, str],
    *,
    capture: bool = False,
    fds: tuple[int, ...] = (),
) -> Iterator[subprocess.Popen[str]]:
    child = subprocess.Popen(
        args,
        cwd=cwd,
        env=env,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE if capture else subprocess.DEVNULL,
        stderr=subprocess.STDOUT,
        pass_fds=fds,
        text=True,
    )
    # Inherit the isolated watchdog group. Clean up the specific foreground process
    # here; the supervisor also checks for group descendants if the worker is killed.
    try:
        yield child
    finally:
        child.terminate()
        try:
            child.wait(timeout=8)
        except subprocess.TimeoutExpired:
            child.kill()
            child.wait(timeout=5)
        if child.stdout:
            child.stdout.close()


def ready(child: subprocess.Popen[str], url: str, status: int) -> None:
    deadline = time.monotonic() + 50
    with httpx.Client(timeout=0.8, trust_env=False, follow_redirects=False) as client:
        while time.monotonic() < deadline:
            if child.poll() is not None:
                raise RuntimeError("Owned service exited before readiness")
            try:
                if client.get(url).status_code == status:
                    return
            except httpx.HTTPError:
                pass
            time.sleep(0.1)
    raise RuntimeError("Owned loopback service did not become ready")


def browser(env: dict[str, str], expected: str | None = None) -> BrowserReceipt:
    env = {**env, "PLOTLOT_JOURNEY_REAL_STACK": "1", "PLOTLOT_OWNED_JOURNEY_FRONTEND": "1"}
    if expected is not None:
        env["PLOTLOT_JOURNEY_RECOVERY_SHA"] = expected
    with process(
        ["npm", "run", "test:e2e:authorized-analyses"], FRONTEND, env, capture=True
    ) as child:
        output, _ = child.communicate(timeout=105 if expected else 150)
        if child.returncode != 0:
            journey = "Read-only browser recovery" if expected else "Initial browser journey"
            # Extract only the numeric source location, never assertion text or payloads.
            spec = "recovery" if expected else "owned"
            match = re.search(
                rf"(?m)^\s*at [^\n]*?authorized-analysis-{spec}\.spec\.ts:(\d{{1,4}}):\d+",
                output,
            )
            line = match.group(1) if match else "unknown"
            raise RuntimeError(
                f"{journey} failed; last reported phase: {browser_phase(output)}; spec line: {line}"
            )
    rows = [
        line.strip()
        for line in output.splitlines()
        if line.strip().startswith('{"') and '"browser_posts"' in line
    ]
    assert len(rows) == 1, "Expected exactly one browser receipt"
    schema = BrowserReceipt if expected else StartedReceipt
    receipt = schema.model_validate_json(rows[0])
    assert receipt.revision == 1
    if expected:
        assert receipt.payload_sha256 == expected and receipt.browser_posts == 0
        if env.get("BYRIGHT_VERIFY_PINNED_GIS") == "1":
            if "journey-phase:pinned-gis-split-confirmed" not in map(
                str.strip, output.splitlines()
            ):
                raise RuntimeError("Missing required public GIS split-parcel browser proof")
            print(
                "Signed browser verified the dated public GIS split and both source fingerprints."
            )
    else:
        assert isinstance(receipt, StartedReceipt)
        assert receipt.analysis_id == ANALYSIS and receipt.recovered_same_receipt
        assert (receipt.pricing_status, receipt.release_status, receipt.browser_posts) == (
            "unpriced",
            "blocked",
            1,
        )
    return receipt


def loopback() -> socket.socket:
    sock = socket.socket()
    try:
        sock.bind(("127.0.0.1", 0))
        return sock
    except BaseException:
        sock.close()
        raise


def verify(db: OwnedDatabase, engine: str, private: Path) -> None:
    base = {"PATH": os.environ["PATH"], "HOME": os.environ["HOME"]}
    with (
        closing(loopback()) as host,
        closing(loopback()) as frontend,
        closing(loopback()) as signing,
    ):
        host.listen()
        frontend_port = str(frontend.getsockname()[1])
        issuer_port = str(signing.getsockname()[1])
        origin = f"http://127.0.0.1:{frontend_port}"
        issuer = f"http://127.0.0.1:{issuer_port}"
        host_origin = f"http://127.0.0.1:{host.getsockname()[1]}"
        host_env = {
            **base,
            "PLOTLOT_ENVIRONMENT": "test",
            "MLFLOW_TRACKING_URI": "sqlite:///:memory:",
            "DATABASE_URL": db.app_url,
            "AUTH_ENABLED": "true",
            "CLERK_ISSUER": issuer,
            "CLERK_JWKS_URL": issuer + "/jwks.json",
            "CLERK_AUDIENCE": "plotlot-local",
            "CLERK_AUTHORIZED_PARTIES": '["http://127.0.0.1:3000"]',
            "PLOTLOT_BYRIGHT_LOCAL_RUNNER": "1",
            "BYRIGHT_PBC_PARCEL_LIVE": "0",
            "BYRIGHT_ENGINE_DATABASE_URL": engine,
        }
        ui_env = {
            **base,
            "PLAYWRIGHT_PORT": frontend_port,
            "PLOTLOT_TASK8_JWKS_PORT": issuer_port,
            "PLOTLOT_APP_ORIGIN": origin,
            "PLOTLOT_TASK8_BACKEND_URL": host_origin,
            "PLOTLOT_TASK8_TOKEN_FILE": str(private / "tokens.json"),
            "NEXT_TELEMETRY_DISABLED": "1",
        }
        if os.environ.get("BYRIGHT_VERIFY_PINNED_GIS") == "1":
            host_env["PLOTLOT_MECKLENBURG_GIS_DIRECTORY"] = str(
                ROOT.parent / ".omo/evidence/public-gis"
            )
            ui_env["BYRIGHT_VERIFY_PINNED_GIS"] = "1"
            seed_map_subject(db)
        cmd = [
            sys.executable,
            "-m",
            "uvicorn",
            "plotlot.api.main:app",
            "--fd",
            str(host.fileno()),
            "--lifespan",
            "off",
            "--ws",
            "none",
            "--no-access-log",
        ]
        # Reserve distinct ports until just before launching the non-inheriting Next/JWKS servers.
        frontend.close()
        signing.close()
        with process(["node", "tests/task8-local-auth-webserver.mjs"], FRONTEND, ui_env) as ui:
            ready(ui, issuer + "/jwks.json", 200)
            ready(ui, origin + "/api/local-auth/session", 204)
            with process(cmd, ROOT, host_env, fds=(host.fileno(),)) as first:
                ready(first, host_origin + "/api/v1/me/workspace-options", 401)
                saved = browser(ui_env)
                assert_durable(db, engine, saved)
                from tests.security.test_deal_decision_revisions import _store_authority
                from uuid import uuid4

                packet, _ = _store_authority(
                    db,
                    ANALYSIS,
                    saved.run_id,
                    saved.payload_sha256,
                    workspace=WORKSPACE,
                    organization=ORG,
                )
                tokens = json.loads((private / "tokens.json").read_text())
                with httpx.Client(base_url=host_origin, trust_env=False, timeout=45) as client:
                    path = f"/api/v1/analyses/{ANALYSIS}/deal-decisions"
                    params = {"workspace_id": WORKSPACE}
                    action = {
                        "expected_revision": 1,
                        "expected_parent_sha256": saved.payload_sha256,
                        "packet_sha256": packet,
                        "idempotency_key": str(uuid4()),
                    }
                    recorded = client.post(
                        path,
                        params=params,
                        json=action,
                        headers={"Authorization": "Bearer " + tokens["tenant_a_analyst"]},
                    )
                    assert (
                        recorded.status_code == 200
                        and recorded.json()["stage"] == "packet-recorded"
                    )
                    approval = {
                        **action,
                        "expected_revision": 2,
                        "idempotency_key": str(uuid4()),
                        "expected_parent_sha256": recorded.json()["revision_sha256"],
                    }
                    denied = client.post(
                        path + "/approval",
                        params=params,
                        json=approval,
                        headers={"Authorization": "Bearer " + tokens["tenant_a_reviewer"]},
                    )
                    assert denied.status_code == 403, "Membership alone must not authorize approval"
                    with (
                        closing(psycopg2.connect(db.admin_url)) as conn,
                        conn,
                        conn.cursor() as cur,
                    ):
                        cur.execute(
                            """INSERT INTO plotlot.deal_qualifications
                            (workspace_id,analysis_id,tenant_id,engine_run_id,root_sha,qualification_id,
                             user_id,clerk_org,credential_ref,purpose,valid_from,valid_until)
                            VALUES (%s,%s,%s,%s,%s,%s,'tenant-a-reviewer',%s,'test-only',
                            'exhaustive-comp-review',now(),now()+interval '1 hour')""",
                            (
                                WORKSPACE,
                                ANALYSIS,
                                "tenant_" + sha256(ORG.encode()).hexdigest(),
                                saved.run_id.removeprefix("engrun_"),
                                saved.payload_sha256,
                                str(uuid4()),
                                ORG,
                            ),
                        )
                    response = client.post(
                        path + "/approval",
                        params=params,
                        json=approval,
                        headers={"Authorization": "Bearer " + tokens["tenant_a_reviewer"]},
                    )
                    assert response.status_code == 200
                    approved = response.json()
                    assert approved["stage"] == "packet-approved" and approved["revision"] == 3
                    assert approved["parent_sha256"] == recorded.json()["revision_sha256"]
                print(
                    "First browser and restricted stores agree:",
                    saved.model_dump_json(),
                    flush=True,
                )
            with process(cmd, ROOT, host_env, fds=(host.fileno(),)) as fresh:
                assert fresh.pid != first.pid
                ready(fresh, host_origin + "/api/v1/me/workspace-options", 401)
                with httpx.Client(base_url=host_origin, trust_env=False, timeout=15) as client:
                    result = client.get(
                        path,
                        params=params,
                        headers={"Authorization": "Bearer " + tokens["tenant_a_viewer"]},
                    )
                    assert result.status_code == 200 and result.json() == approved
                recovered = browser(ui_env, saved.payload_sha256)
                assert recovered.run_id == saved.run_id, "Run identity changed after host restart"
                assert_durable(db, engine, recovered)
                print(
                    "Fresh host, browser and stores agree:", recovered.model_dump_json(), flush=True
                )


if __name__ == "__main__":
    if not __debug__ or len(sys.argv) != 1:
        raise RuntimeError("Assertions required; no arguments allowed")
    scratch = Path(os.environ["PLOTLOT_JOURNEY_SCRATCH"])
    owner = UUID(os.environ["PLOTLOT_JOURNEY_OWNER"])
    with owned_postgres(owner_tag=owner) as database:
        engine_url = os.environ["BYRIGHT_ENGINE_DATABASE_URL"]
        seed_owned_workspace(database, engine_url)
        verify(database, engine_url, scratch)
    with (scratch / "verified").open("x") as marker:
        marker.write(str(owner))
