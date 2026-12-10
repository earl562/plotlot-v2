"""Ephemeral, local host-migration database. Never consumes a supplied DSN."""

import json
import os
import re
import secrets
import subprocess
import sys
import time
from collections.abc import Callable, Iterator
from contextlib import closing, contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from uuid import UUID, uuid4

import psycopg2

ROOT = Path(__file__).resolve().parents[2]
IMAGE = "pgvector/pgvector@sha256:1d533553fefe4f12e5d80c7b80622ba0c382abb5758856f52983d8789179f0fb"
LABEL = "org.plotlot.workspace-admission-test"


@dataclass(frozen=True, slots=True)
class OwnedDatabase:
    admin_url: str = field(repr=False)
    app_url: str = field(repr=False)

    def migrate(self, revision: str) -> None:
        subprocess.run(
            [sys.executable, "-m", "alembic", "upgrade", revision],
            cwd=ROOT,
            env={
                "PATH": os.environ["PATH"],
                "DATABASE_URL": self.admin_url,
                "MLFLOW_TRACKING_URI": "sqlite:///:memory:",
                "PLOTLOT_ENVIRONMENT": "test",
            },
            check=True,
            timeout=90,
        )


def _local_docker(env: dict[str, str]) -> Callable[..., str]:
    if not __debug__:
        raise RuntimeError("Ownership checks must not be disabled")

    def docker(*args: str) -> str:
        return subprocess.run(
            ["docker", *args], env=env, check=True, capture_output=True, text=True, timeout=45
        ).stdout.strip()

    endpoint = docker("context", "inspect", "--format", "{{.Endpoints.docker.Host}}")
    assert endpoint.startswith("unix:///")

    def local(*args: str) -> str:
        return docker("--host", endpoint, *args)

    return local


def _remove_owned(local: Callable[..., str], tag: UUID, expected: str | None = None) -> None:
    label = f"{LABEL}={tag}"
    selector = ("--no-trunc", "--filter", f"label={label}")
    owned = local("ps", "-aq", *selector)
    if owned:
        assert re.fullmatch("[0-9a-f]{64}", owned) and (expected is None or owned == expected)
        identity = local(
            "inspect",
            "--format",
            '{{.Id}} {{.Name}} {{.Config.Image}} {{index .Config.Labels "' + LABEL + '"}}',
            owned,
        )
        assert identity == f"{owned} /plotlot-r7-{tag} {IMAGE} {tag}"
        mounts = json.loads(local("inspect", "--format", "{{json .Mounts}}", owned))
        assert [(m["Type"], m["Destination"]) for m in mounts] == [
            ("tmpfs", "/var/lib/postgresql/data")
        ]
        local("rm", "--force", owned)
    assert local("ps", "-aq", *selector) == ""
    print(f"Cleanup confirmed: no container with {label}; database was tmpfs")


def recover_owned_postgres(tag: UUID) -> None:
    """Parent watchdog may recheck only its exact, invocation-labelled fixture."""
    _remove_owned(_local_docker({"PATH": os.environ["PATH"], "HOME": os.environ["HOME"]}), tag)


@contextmanager
def owned_postgres(
    *, owner_tag: UUID | None = None, initialize_schema: bool = True
) -> Iterator[OwnedDatabase]:
    env = {"PATH": os.environ["PATH"], "HOME": os.environ["HOME"]}
    local = _local_docker(env)

    owner_tag = owner_tag or uuid4()
    tag = str(owner_tag)
    name = f"plotlot-r7-{tag}"
    owner = f"{LABEL}={tag}"
    secret = secrets.token_hex(24)
    env["POSTGRES_PASSWORD"] = secret

    def check(container: str) -> None:
        assert re.fullmatch("[0-9a-f]{64}", container)
        identity = local(
            "inspect",
            "--format",
            '{{.Id}} {{.Name}} {{index .Config.Labels "' + LABEL + '"}}',
            container,
        )
        assert identity == f"{container} /{name} {tag}"

    container: str | None = None
    try:
        container = local(
            "create",
            "--pull=never",
            "--name",
            name,
            "--label",
            owner,
            "--mount",
            "type=tmpfs,destination=/var/lib/postgresql/data",
            "-p",
            "127.0.0.1::5432",
            "-e",
            "POSTGRES_PASSWORD",
            "-e",
            "POSTGRES_DB=workspace_test",
            IMAGE,
        )
        check(container)
        mounts = json.loads(local("inspect", "--format", "{{json .Mounts}}", container))
        assert [(m["Type"], m["Destination"]) for m in mounts] == [
            ("tmpfs", "/var/lib/postgresql/data")
        ]
        local("start", container)
        port = local("port", container, "5432/tcp")
        assert re.fullmatch(r"127\.0\.0\.1:[1-9][0-9]{0,4}", port)
        admin_url = f"postgresql://postgres:{secret}@{port}/workspace_test"
        deadline = time.monotonic() + 45
        while True:
            try:
                conn = psycopg2.connect(admin_url, connect_timeout=2)
                break
            except psycopg2.OperationalError:
                if time.monotonic() >= deadline:
                    raise
                time.sleep(0.1)
        query = "SELECT system_identifier::text FROM pg_control_system()"
        with closing(conn), conn.cursor() as cursor:
            cursor.execute(query)
            cluster = cursor.fetchone()[0]
        assert cluster == local("exec", container, "psql", "-XAt", "-U", "postgres", "-c", query)
        app_secret = secrets.token_hex(24)
        database = OwnedDatabase(
            admin_url, f"postgresql://plotlot_app:{app_secret}@{port}/workspace_test"
        )
        if initialize_schema:
            database.migrate("015_leased_jobs_outbox")
            with closing(psycopg2.connect(admin_url)) as conn, conn, conn.cursor() as cursor:
                cursor.execute("ALTER ROLE plotlot_app LOGIN PASSWORD %s", (app_secret,))
        print(f"Owned host DB: {container} label={owner} port={port} cluster={cluster}")
        yield database
    finally:
        # Recover by the invocation's unique label even if create timed out.
        _remove_owned(local, owner_tag, container)
