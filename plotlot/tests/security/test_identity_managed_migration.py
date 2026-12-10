"""A hosted database owner must be able to initialize tenant isolation without superuser."""

import secrets
import os
import subprocess
import sys
from contextlib import closing
from urllib.parse import urlsplit

import psycopg2
import pytest
from tests.security.owned_workspace_postgres import OwnedDatabase, owned_postgres


def test_managed_owner_can_initialize_a_restricted_workspace_directory() -> None:
    with owned_postgres(initialize_schema=False) as database:
        password = secrets.token_hex(24)
        admin = urlsplit(database.admin_url)
        managed_url = (
            f"postgresql://stage_migrator:{password}@{admin.hostname}:{admin.port}{admin.path}"
        )
        with closing(psycopg2.connect(database.admin_url)) as conn, conn, conn.cursor() as cur:
            cur.execute("CREATE ROLE stage_migrator LOGIN CREATEROLE PASSWORD %s", (password,))
            cur.execute("ALTER DATABASE workspace_test OWNER TO stage_migrator")
            cur.execute("CREATE EXTENSION vector")

        OwnedDatabase(managed_url, database.app_url).migrate("head")
        with closing(psycopg2.connect(database.admin_url)) as conn, conn, conn.cursor() as cur:
            cur.execute("INSERT INTO workspaces(id,name) VALUES ('a','A'), ('b','B')")
            cur.execute("""INSERT INTO workspace_members(id,workspace_id,user_id)
                VALUES ('one','a','test-a'),('two','b','test-b')""")
        with closing(psycopg2.connect(managed_url)) as conn, conn, conn.cursor() as cur:
            cur.execute(
                "ALTER ROLE plotlot_app LOGIN PASSWORD %s", (urlsplit(database.app_url).password,)
            )
        with closing(psycopg2.connect(database.app_url)) as conn, conn.cursor() as cur:
            cur.execute("""SELECT current_user, rolsuper, rolbypassrls, rolcreaterole,
                row_security_active('public.workspace_members'::regclass)
                FROM pg_roles WHERE rolname = current_user""")
            assert cur.fetchone() == ("plotlot_app", False, False, False, True)
            cur.execute("SELECT workspace_id FROM public.workspace_members")
            assert cur.fetchall() == []
            cur.execute("SELECT set_config('app.tenant_id','a',true)")
            cur.execute("SELECT workspace_id FROM public.workspace_members")
            assert cur.fetchall() == [("a",)]


@pytest.mark.parametrize(
    ("mode", "unsafe"),
    [
        ("serve", {"STAGING_OWNER_URL": "postgres://user:fake@example.invalid/staging"}),
        ("initialize", {"STAGING_OWNER_URL": "postgres://user:fake@other.invalid/plotlot_staging"}),
        ("serve", {"DATABASE_URL": "postgres://user:fake@other.invalid/other"}),
        ("serve", {"RENDER_SERVICE_ID": "srv-other"}),
    ],
)
def test_staging_launcher_refuses_untrusted_configuration_before_connecting(mode, unsafe):
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "plotlot.staging_db",
            mode,
            "srv-test",
            "dpg-test-a",
            "plotlot_staging",
        ],
        env={
            "PATH": os.environ["PATH"],
            "PYTHONPATH": os.environ.get("PYTHONPATH", ""),
            "RENDER_SERVICE_ID": "srv-test",
            "AUTH_ENABLED": "true",
            "PLOTLOT_ENVIRONMENT": "test",
            "STAGING_APP_PASSWORD": "synthetic-long-runtime-password",
            **unsafe,
        },
        capture_output=True,
        text=True,
        timeout=5,
    )
    assert (result.returncode, result.stdout, result.stderr.strip()) == (
        1,
        "",
        "Staging startup stopped: ValueError",
    )


def test_stale_staging_issuer_stops_launcher_before_database_or_traffic():
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "plotlot.staging_db",
            "serve",
            "srv-test",
            "dpg-test-a",
            "plotlot_staging",
        ],
        env={
            "PATH": os.environ["PATH"],
            "PYTHONPATH": os.environ.get("PYTHONPATH", ""),
            "RENDER_SERVICE_ID": "srv-test",
            "AUTH_ENABLED": "true",
            "PLOTLOT_ENVIRONMENT": "test",
            "STAGING_APP_PASSWORD": "synthetic-long-runtime-password",
            "CLERK_ISSUER": "https://stale.invalid",
        },
        capture_output=True,
        text=True,
        timeout=5,
    )
    assert result.returncode == 1
    assert result.stdout == ""
    assert result.stderr.strip() == "Staging startup stopped: check CLERK_ISSUER"
