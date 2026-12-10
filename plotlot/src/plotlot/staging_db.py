"""Offline initialization and restricted startup for the isolated Render Preview service."""

import os
import re
import subprocess
import sys
from contextlib import closing
from urllib.parse import quote, urlsplit

import psycopg2
from psycopg2.extensions import encrypt_password

from plotlot.staging_identity import StagingIdentityError, verify_config


def main() -> None:
    mode, expected_service, host, dbname = sys.argv[1:]
    env = os.environ
    if not (
        expected_service == env.get("RENDER_SERVICE_ID")
        and re.fullmatch(r"srv-[a-z0-9]+", expected_service)
        and re.fullmatch(r"dpg-[a-z0-9]+-a", host)
        and dbname == "plotlot_staging"
        and env.get("PLOTLOT_ENVIRONMENT") == "test"
        and env.get("AUTH_ENABLED") == "true"
        and not env.get("DATABASE_URL")
        and mode in {"initialize", "serve"}
    ):
        raise ValueError("invalid staging coordinates or mode")
    pw = env.pop("STAGING_APP_PASSWORD")
    if len(pw) < 24:
        raise ValueError("runtime password too short")
    url = f"postgresql://plotlot_app:{quote(pw, safe='')}@{host}/{dbname}"
    owner = env.pop("STAGING_OWNER_URL", None)
    if mode == "initialize":
        parts = urlsplit(owner or "")
        if not (
            parts.scheme in {"postgres", "postgresql"}
            and parts.hostname == host
            and parts.port in (5432, None)
            and parts.path == "/" + dbname
            and parts.username not in {None, "", "plotlot_app"}
            and parts.password
            and not parts.query
            and not parts.fragment
        ):
            raise ValueError("invalid private owner reference")
        subprocess.run(
            [sys.executable, "-m", "alembic", "upgrade", "head"],
            env={**env, "DATABASE_URL": owner, "PGSSLMODE": "require"},
            check=True,
            timeout=180,
        )
        with closing(psycopg2.connect(owner, sslmode="require")) as c, c, c.cursor() as cur:
            verifier = encrypt_password(pw, "plotlot_app", c, algorithm="scram-sha-256")
            cur.execute("ALTER ROLE plotlot_app LOGIN PASSWORD %s", (verifier,))
    elif owner is not None:
        raise ValueError("remove owner reference before serving")

    if mode == "serve":
        verify_config(env)
    with closing(psycopg2.connect(url, sslmode="require")) as c, c.cursor() as cur:
        cur.execute("""SELECT current_user,current_database(),rolsuper,rolbypassrls,
            rolcreaterole,rolcreatedb,rolreplication,
            EXISTS(SELECT FROM pg_auth_members WHERE member=r.oid),
            row_security_active('public.workspace_members'::regclass),
            EXISTS(SELECT FROM pg_policies WHERE schemaname='public' AND
                   tablename='workspace_members' AND policyname='workspace_member_directory')
            FROM pg_roles r WHERE rolname=current_user""")
        if cur.fetchone() != (
            "plotlot_app",
            dbname,
            False,
            False,
            False,
            False,
            False,
            False,
            True,
            True,
        ):
            raise ValueError("database role or schema not ready")
    if mode == "initialize":
        print(
            "STAGING_INITIALIZED: restricted login, directory policy and private TLS verified",
            flush=True,
        )
        return
    env.update(DATABASE_URL=url, PGSSLMODE="require")
    os.execlp(
        "uvicorn",
        "uvicorn",
        "plotlot.api.main:app",
        "--host",
        "0.0.0.0",
        "--port",
        env["PORT"],
        "--workers",
        "1",
    )


if __name__ == "__main__":
    try:
        main()
    except StagingIdentityError as exc:
        print(f"Staging startup stopped: check {exc}", file=sys.stderr, flush=True)
        sys.exit(1)
    except Exception as exc:
        # Driver exceptions can include a connection string or a prepared statement.
        print(f"Staging startup stopped: {type(exc).__name__}", file=sys.stderr, flush=True)
        sys.exit(1)
