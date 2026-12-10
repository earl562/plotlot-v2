"""Add the explicit Clerk organization on a workspace member grant."""

import sqlalchemy as sa
from alembic import op

revision = "016_member_clerk_org"
down_revision = "015_leased_jobs_outbox"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # A workspace UUID is not an organization identifier. Legacy grants stay unmapped.
    op.add_column("workspace_members", sa.Column("clerk_organization_id", sa.String(120)))
    op.create_index(
        "ix_workspace_members_clerk_organization_id", "workspace_members", ["clerk_organization_id"]
    )


def downgrade() -> None:
    op.drop_index("ix_workspace_members_clerk_organization_id", table_name="workspace_members")
    op.drop_column("workspace_members", "clerk_organization_id")
