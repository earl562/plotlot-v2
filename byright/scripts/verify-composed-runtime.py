"""Exercise a specified LOCAL image ID; never use a caller's DB, token, network or port."""

import json
import os
import re
import secrets
import signal
import subprocess
import sys
import time
from collections.abc import Mapping, Sequence
from types import FrameType
from typing import TypedDict
from uuid import uuid4

HOST_IMAGE = "pgvector/pgvector@sha256:1d533553fefe4f12e5d80c7b80622ba0c382abb5758856f52983d8789179f0fb"
ENGINE_IMAGE = "postgis/postgis@sha256:44126d872ac91993766c341e369c539e8196614321765d36a6f1bab0419a5fa5"
LABEL = "org.byright.composed-verification"
ID = re.compile(r"[a-f0-9]{64}")


class _ClientResult(TypedDict):
    receipt: dict[str, str | int]
    elapsed_ms: int


def docker(
    args: Sequence[str],
    *,
    env: Mapping[str, str] | None = None,
    stdin: str | None = None,
    timeout: int = 90,
    combined: bool = False,
) -> str:
    # Do not forward ambient DB/provider/Docker settings or print command arguments, logs or DSNs.
    result = subprocess.run(
        ["docker", *args],
        env={"HOME": os.environ["HOME"], "PATH": os.environ["PATH"], **(env or {})},
        input=stdin,
        text=True,
        capture_output=True,
        timeout=timeout,
    )
    if result.returncode:
        kinds = re.findall(
            r"^(?:[A-Za-z_]+\.)*([A-Za-z]+(?:Error|Exception))(?:: (\d{3}))?",
            result.stderr,
            re.M,
        )
        if kinds:
            print("Child failure category:", kinds[-1], file=sys.stderr)
        raise RuntimeError(f"Docker operation failed (exit {result.returncode})")
    return (result.stdout + (result.stderr if combined else "")).strip()


# Sent on stdin to a fresh Python client INSIDE the actual API container. Only the temporary
# public key is served, bound to that container's loopback. Requests go through stock Uvicorn,
# real Clerk JWT verification, migrated host admission, packaged Node and restricted R6 storage.
CLIENT = """
import http.server, json, os, subprocess, sys, threading, time, urllib.error, urllib.request
import jwt
from cryptography.hazmat.primitives.asymmetric import rsa
from jwt.algorithms import RSAAlgorithm
from plotlot.api.identity_runner import MODULE

assert os.getuid() != 0 and MODULE.is_file()
assert subprocess.check_output(["node","--version"],text=True).strip()=="v24.23.0"
assert os.environ["BYRIGHT_PBC_PARCEL_LIVE"]=="0"
key=rsa.generate_private_key(public_exponent=65537,key_size=2048)
class Keys(http.server.BaseHTTPRequestHandler):
    def log_message(self,*args): pass
    def do_GET(self):
        self.send_response(200); self.end_headers()
        self.wfile.write(json.dumps({"keys":[dict(RSAAlgorithm.to_jwk(key.public_key(),as_dict=True),kid="case",use="sig")]}).encode())
server=http.server.HTTPServer(("127.0.0.1",9981),Keys)
threading.Thread(target=server.serve_forever,daemon=True).start()
try:
    analysis, workspace, idem, mode = sys.argv[1:]
    now=int(time.time())
    token=jwt.encode(dict(sub="analyst",org_id="org_case",iss="case",aud="case",
        azp="case",iat=now,nbf=now-1,exp=now+90,jti="synthetic"),key,algorithm="RS256",headers={"kid":"case"})
    url=f"http://127.0.0.1:8000/api/v1/analyses/{analysis}/identity-screen?workspace_id={workspace}"
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
    def request(method, signed=True):
        headers={"Content-Type":"application/json"}
        if signed: headers["Authorization"]="Bearer "+token
        body=json.dumps(dict(idempotency_key=idem,expected_revision=0)).encode() if method=="POST" else None
        try:
            with opener.open(urllib.request.Request(url,data=body,method=method,headers=headers),timeout=42) as response:
                return response.status,json.load(response)
        except urllib.error.HTTPError as exc:
            return exc.code,None
    deadline=time.monotonic()+50
    while True:
        try: denied,_=request("GET",False); break
        except urllib.error.URLError:
            if time.monotonic()>=deadline: raise
            time.sleep(0.2)
    assert denied==401,denied
    started=time.monotonic()
    status,receipt=request("POST" if mode=="initial" else "GET")
    assert status==200,status
    assert receipt["analysis_id"]==analysis and receipt["state"]=="recorded"
    assert (receipt["revision"],receipt["code"],receipt["pricing_status"],receipt["release_status"]) == (
        1,"identity-unavailable","unpriced","blocked")
    if mode=="restart": assert request("POST")== (200,receipt)
    print(json.dumps(dict(receipt=receipt, elapsed_ms=round((time.monotonic()-started)*1000))))
finally:
    server.shutdown(); server.server_close()
"""


def verify(image: str) -> None:
    if not __debug__ or not re.fullmatch(r"sha256:[a-f0-9]{64}", image):
        raise ValueError(
            "Pass the immutable local Docker image ID; never a tag or a DSN"
        )
    endpoint = docker(["context", "inspect", "--format", "{{.Endpoints.docker.Host}}"])
    if not endpoint.startswith("unix:///"):
        raise RuntimeError("Local Unix-socket Docker required")

    def run(
        args: Sequence[str],
        *,
        env: Mapping[str, str] | None = None,
        stdin: str | None = None,
        combined: bool = False,
    ) -> str:
        return docker(
            ["--host", endpoint, *args], env=env, stdin=stdin, combined=combined
        )

    owner = str(uuid4())
    marker = f"{LABEL}={owner}"
    network = f"byright-case-{owner}"
    tracked_names = set()

    def launch(
        name: str,
        img: str,
        args: Sequence[str] = (),
        env: Mapping[str, str] | None = None,
        extra: Sequence[str] = (),
        wait: bool = False,
    ) -> str:
        name = f"{network}-{name}"
        tracked_names.add("/" + name)
        variables = [x for var in (env or {}) for x in ("-e", var)]
        result = run(
            [
                "create",
                "--pull=never",
                "--memory",
                "1g",
                "--cpus",
                "2",
                "--pids-limit",
                "256",
                "--label",
                marker,
                "--name",
                name,
                "--network",
                network,
                *extra,
                *variables,
                img,
                *args,
            ],
            env=env,
        )
        assert ID.fullmatch(result)
        run(["start", result])
        if wait:
            assert run(["wait", result]) == "0", f"{name.rsplit('-', 1)[-1]} failed"
        return result

    def sql(container: str, statement: str, *, tcp_password: str | None = None) -> str:
        tcp_args = ["-e", "PGPASSWORD"] if tcp_password is not None else []
        return run(
            [
                "exec",
                "-i",
                *tcp_args,
                container,
                "psql",
                *(["-h", "127.0.0.1", "-w"] if tcp_password is not None else []),
                "-v",
                "ON_ERROR_STOP=1",
                "-XAtq",
                "-U",
                "postgres",
                "-d",
                "case_db",
            ],
            stdin=statement,
            env={"PGPASSWORD": tcp_password} if tcp_password is not None else None,
        )

    def database(alias: str, image_id: str) -> tuple[str, str]:
        password = secrets.token_hex(24)
        db = launch(
            alias,
            image_id,
            env={"POSTGRES_PASSWORD": password, "POSTGRES_DB": "case_db"},
            extra=[
                "--network-alias",
                alias,
                "--tmpfs",
                "/var/lib/postgresql/data:size=256m",
            ],
        )
        deadline = time.monotonic() + 60
        while True:
            try:
                # The temporary init server already answers local socket queries but never TCP.
                signature = sql(
                    db,
                    "SELECT current_database(),current_user,current_schema(),inet_server_addr();",
                    tcp_password=password,
                )
                if signature == "case_db|postgres|public|127.0.0.1":
                    print(f"Ready via authenticated final TCP listener: {alias}")
                    break
            except RuntimeError:
                pass
            if time.monotonic() > deadline:
                raise RuntimeError("Disposable DB did not start")
            time.sleep(0.25)
        return db, password

    def stop(_signum: int, _frame: FrameType | None) -> None:
        raise KeyboardInterrupt

    old_signals = {
        sig: signal.signal(sig, stop) for sig in (signal.SIGTERM, signal.SIGINT)
    }
    stage = "network"
    try:
        net = run(["network", "create", "--internal", "--label", marker, network])
        assert ID.fullmatch(net)
        stage = "disposable databases"
        host, host_admin = database("hostdb", HOST_IMAGE)
        engine, engine_admin = database("enginedb", ENGINE_IMAGE)
        # Distinct DB names as well as roles are mandatory in LocalRunner.configured().
        sql(engine, "CREATE DATABASE case_engine;")
        host_url = f"postgresql://postgres:{host_admin}@hostdb/case_db"
        engine_url = f"postgresql://postgres:{engine_admin}@enginedb/case_engine"
        stage = "packaged migrations"
        base = {
            "MLFLOW_TRACKING_URI": "sqlite:///:memory:",
            "PLOTLOT_ENVIRONMENT": "test",
        }
        launch(
            "hostmigration",
            image,
            ["alembic", "upgrade", "head"],
            {**base, "DATABASE_URL": host_url},
            wait=True,
        )
        migrate = """import {Pool} from 'pg'; import {migrateCandidateScreenStore} from './dist/candidate-screen-migration.js';
const p=new Pool({connectionString:process.env.ENGINE_ADMIN}); try{await migrateCandidateScreenStore(p)}finally{await p.end()}"""
        launch(
            "enginemigration",
            image,
            ["node", "--input-type=module", "-e", migrate],
            {"ENGINE_ADMIN": engine_url},
            ["-w", "/app/byright/packages/data"],
            wait=True,
        )
        stage = "synthetic fixture"
        w, p, s, a, k = (str(uuid4()) for _ in range(5))
        app_pw, child_pw = secrets.token_hex(24), secrets.token_hex(24)
        sql(
            host,
            f"""
ALTER ROLE plotlot_app LOGIN PASSWORD '{app_pw}';
INSERT INTO workspaces(id,name) VALUES ('{w}','synthetic');
INSERT INTO workspace_members(id,workspace_id,user_id,role,clerk_organization_id)
VALUES ('{uuid4()}','{w}','analyst','analyst','org_case');
INSERT INTO projects(id,workspace_id,name) VALUES ('{p}','{w}','synthetic');
INSERT INTO sites(id,workspace_id,project_id,address,parcel_id,facts_json)
VALUES ('{s}','{w}','{p}','Synthetic Street','99999999999999999','{{"county":"palm-beach","municipality":"West Palm Beach"}}');
INSERT INTO analyses(id,workspace_id,project_id,site_id,name,skill_name,metadata_json)
VALUES ('{a}','{w}','{p}','{s}','Synthetic','identity','{{"development_program_id":"case","acquisition_profile":
{{"buyer_kind":"private-investor","strategy":"hold","target_margin_basis_points":1200}}}}');""",
        )
        sql(
            engine,
            f"CREATE ROLE case_reader LOGIN NOSUPERUSER NOBYPASSRLS PASSWORD '{child_pw}' IN ROLE byright_engine;",
        )
        env = {
            **base,
            "DATABASE_URL": f"postgresql://plotlot_app:{app_pw}@hostdb/case_db",
            "BYRIGHT_ENGINE_DATABASE_URL": f"postgresql://case_reader:{child_pw}@enginedb/case_engine",
            "PLOTLOT_BYRIGHT_LOCAL_RUNNER": "1",
            "CLERK_JWKS_URL": "http://127.0.0.1:9981/keys",
            "CLERK_ISSUER": "case",
            "CLERK_AUDIENCE": "case",
            "CLERK_AUTHORIZED_PARTIES": '["case"]',
        }
        stage = "packaged HTTP start"
        api = launch(
            "api",
            image,
            env=env,
            extra=[
                "--read-only",
                "--tmpfs",
                "/tmp",
                "--cap-drop=ALL",
                "--security-opt",
                "no-new-privileges",
            ],
        )

        def request(mode: str) -> _ClientResult:
            try:
                return json.loads(
                    run(["exec", "-i", api, "python", "-", a, w, k, mode], stdin=CLIENT)
                )
            except RuntimeError:
                logs = run(["logs", "--tail", "300", api], combined=True)
                kinds = re.findall(
                    r"\b([A-Za-z][A-Za-z0-9_]*(?:Error|Exception))\b", logs
                )
                frames = re.findall(
                    r'File "/app/plotlot/src/plotlot/([\w/]+\.py)", line (\d+)', logs
                )
                print(
                    "API exception classes and source locations:",
                    list(dict.fromkeys(kinds))[-8:],
                    frames[-8:],
                )
                state = json.loads(run(["inspect", "--format", "{{json .State}}", api]))
                print(
                    "API process running:", state["Running"], "exit:", state["ExitCode"]
                )
                raise

        first = request("initial")
        stage = "fresh process HTTP read and idempotent POST"
        run(["restart", "--time", "5", api])
        second = request("restart")
        assert first["receipt"] == second["receipt"]
        stage = "independent durable outcome"
        counts = run(
            [
                "exec",
                "-i",
                engine,
                "psql",
                "-v",
                "ON_ERROR_STOP=1",
                "-XAtq",
                "-U",
                "postgres",
                "-d",
                "case_engine",
            ],
            stdin="SELECT count(*),min(payload_sha256),min(parcel_attempt->>'mode'),min(parcel_attempt->>'outcome') FROM byright.engine_revisions;",
        )
        digest = first["receipt"]["payload_sha256"]
        assert (
            isinstance(digest, str)
            and re.fullmatch("[a-f0-9]{64}", digest)
            and counts == f"1|{digest}|disabled|not-attempted"
        )
        print(
            json.dumps(
                {
                    "image": image,
                    "revision": 1,
                    "sha256": digest,
                    "outcome": "unpriced",
                    "first_http_ms": first["elapsed_ms"],
                    "restart_read_and_retry_ms": second["elapsed_ms"],
                    "evidence_mode": "synthetic-live-off",
                    "recorded_revisions": 1,
                    "unauthorized": 401,
                }
            )
        )
    except (RuntimeError, AssertionError, subprocess.TimeoutExpired) as exc:
        # Error text or docker/subprocess argv can contain credentials; surface only the phase.
        raise RuntimeError(
            f"Composed artifact check failed during {stage}: {type(exc).__name__}"
        ) from None
    finally:
        try:
            owned = run(
                ["ps", "-aq", "--no-trunc", "--filter", f"label={marker}"]
            ).splitlines()
            for cid in owned:
                assert ID.fullmatch(cid)
                meta = json.loads(run(["inspect", cid]))[0]
                assert (
                    meta["Id"] == cid
                    and meta["Name"] in tracked_names
                    and meta["Config"]["Labels"][LABEL] == owner
                )
                assert not any(m["Type"] in {"volume", "bind"} for m in meta["Mounts"])
                run(["rm", "--force", cid])
            networks = run(
                ["network", "ls", "-q", "--no-trunc", "--filter", f"label={marker}"]
            ).splitlines()
            for nid in networks:
                assert ID.fullmatch(nid)
                m = json.loads(run(["network", "inspect", nid]))[0]
                assert (
                    m["Name"] == network
                    and m["Id"] == nid
                    and m["Labels"][LABEL] == owner
                    and m["Internal"]
                    and not m["Containers"]
                )
                run(["network", "rm", nid])
            assert not run(["ps", "-aq", "--filter", f"label={marker}"])
            assert not run(["network", "ls", "-q", "--filter", f"label={marker}"])
            print("Cleanup confirmed: no invocation-owned containers or network.")
        finally:
            for sig, previous in old_signals.items():
                signal.signal(sig, previous)


if __name__ == "__main__":
    verify(sys.argv[1])
