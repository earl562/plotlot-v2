"""A hosted database owner must be able to initialize tenant isolation without superuser."""

import secrets
from contextlib import closing
from urllib.parse import urlsplit

import psycopg2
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
