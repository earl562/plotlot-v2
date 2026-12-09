"""Allow only the signed subject's current organization grants during discovery."""

from alembic import op

revision = "019_workspace_discovery"
down_revision = "018_deal_decision_revisions"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""CREATE INDEX workspace_member_directory_idx
        ON public.workspace_members (clerk_organization_id, user_id, workspace_id)""")
    op.execute("""CREATE POLICY workspace_member_directory ON public.workspace_members
        FOR SELECT TO plotlot_app USING (
            nullif(current_setting('app.tenant_id', true), '') IS NULL
            AND user_id = nullif(current_setting('app.directory_subject', true), '')
            AND clerk_organization_id = nullif(current_setting('app.directory_org', true), '')
        )""")


def downgrade() -> None:
    op.execute("DROP POLICY workspace_member_directory ON public.workspace_members")
    op.execute("DROP INDEX public.workspace_member_directory_idx")
