"""R8 host migration, forced RLS, minimum grants, and rollback on an invocation-owned cluster."""

from contextlib import closing
import os
import subprocess
import sys

import psycopg2
from tests.security.owned_workspace_postgres import ROOT, owned_postgres


def test_screen_reservation_migration_and_rollback() -> None:
    with owned_postgres() as database:
        database.migrate("head")
        with closing(psycopg2.connect(database.app_url)) as conn, conn.cursor() as cur:
            cur.execute("""SELECT relrowsecurity,relforcerowsecurity,
                has_table_privilege(current_user,oid,'SELECT'),
                has_table_privilege(current_user,oid,'INSERT'),
                has_table_privilege(current_user,oid,'UPDATE'),
                has_table_privilege(current_user,oid,'DELETE'), pg_has_role(relowner,'MEMBER')
                FROM pg_class WHERE oid='plotlot.identity_screen_starts'::regclass""")
            assert cur.fetchone() == (True, True, True, True, False, False, False)
        # Safe rollback qualification only on this invocation's disposable, empty R8 table.
        subprocess.run(
            [sys.executable, "-m", "alembic", "downgrade", "016_member_clerk_org"],
            env={
                "PATH": os.environ["PATH"],
                "DATABASE_URL": database.admin_url,
                "MLFLOW_TRACKING_URI": "sqlite:///:memory:",
                "PLOTLOT_ENVIRONMENT": "test",
            },
            cwd=ROOT,
            check=True,
            timeout=90,
        )
        with closing(psycopg2.connect(database.admin_url)) as conn, conn.cursor() as cur:
            cur.execute(
                "SELECT to_regclass('plotlot.identity_screen_starts'),version_num FROM alembic_version"
            )
            assert cur.fetchone() == (None, "016_member_clerk_org")
        database.migrate("head")
        with closing(psycopg2.connect(database.app_url)) as conn, conn.cursor() as cur:
            cur.execute("SELECT count(*) FROM plotlot.identity_screen_starts")
            assert cur.fetchone() == (0,)
