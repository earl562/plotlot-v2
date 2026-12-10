"""Append-only host admission for the initial identity screen; engine payloads stay in R6."""

from alembic import op

revision = "017_identity_screen_starts"
down_revision = "016_member_clerk_org"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE plotlot.identity_screen_starts (
            workspace_id varchar(36) NOT NULL REFERENCES public.workspaces(id),
            analysis_id varchar(36) NOT NULL REFERENCES public.analyses(id),
            project_id varchar(36) NOT NULL REFERENCES public.projects(id),
            site_id varchar(36) NOT NULL REFERENCES public.sites(id),
            tenant_id varchar(80) NOT NULL, actor_id varchar(80) NOT NULL,
            token_reference varchar(80) NOT NULL, idempotency_key uuid NOT NULL,
            intent_sha256 char(64) NOT NULL, request_sha256 char(64) NOT NULL,
            request_id uuid NOT NULL UNIQUE, host_run_id uuid NOT NULL UNIQUE,
            engine_run_id uuid NOT NULL UNIQUE, submitted_at timestamptz NOT NULL,
            PRIMARY KEY (workspace_id, idempotency_key),
            UNIQUE (workspace_id, analysis_id)
        )
    """)
    op.execute("ALTER TABLE plotlot.identity_screen_starts ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE plotlot.identity_screen_starts FORCE ROW LEVEL SECURITY")
    op.execute("""
        CREATE POLICY tenant_isolation ON plotlot.identity_screen_starts
        USING (workspace_id = current_setting('app.tenant_id', true))
        WITH CHECK (workspace_id = current_setting('app.tenant_id', true))
    """)
    op.execute("REVOKE ALL ON plotlot.identity_screen_starts FROM PUBLIC, plotlot_app")
    op.execute("GRANT SELECT, INSERT ON plotlot.identity_screen_starts TO plotlot_app")


def downgrade() -> None:
    op.execute("DROP TABLE plotlot.identity_screen_starts")
