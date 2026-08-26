"""Add service_principals.secret_hash, secret_salt, last_used_at.

Revision ID: 021_service_principal_secrets
Revises: 020_parcel_identity
Create Date: 2026-08-26

Gives a service principal a credential a customer's system can actually hold.

Service-principal JWTs are capped at 15 minutes, which is deliberate and also
means a JWT cannot BE the stored credential — nobody redeploys an integration
every quarter hour. The long-lived half is a client secret, exchanged for a
short-lived token at ``POST /api/v1/service-principals/token``.

Only a salted scrypt hash is stored. The secret is shown once, at creation or
rotation, and cannot be recovered afterwards.

Purely additive: three NULLABLE columns on one existing table. No column is
dropped, renamed or retyped, no row is read or rewritten, and no default is
backfilled. Existing rows keep working as pure identity records — they simply
cannot authenticate until rotated, which is the correct posture for a credential
that was never issued.

**This database is shared with MLflow.** Every object here is named explicitly.
Never run ``alembic revision --autogenerate`` against it: autogenerate diffs the
metadata against the whole schema and would emit drops for MLflow's ~40 tables,
which this project's metadata knows nothing about.

Idempotent, following 017 and 020: each column is guarded so the revision is
correct against a database where it may already exist and against a fresh one.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "021_service_principal_secrets"
down_revision: Union[str, None] = "020_parcel_identity"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_TABLE = "service_principals"

_COLUMNS = (
    # Hex scrypt digest (dklen=32 -> 64 hex chars); sized with headroom in case
    # the parameters are ever raised.
    ("secret_hash", sa.String(length=256)),
    # Hex of 16 random bytes -> 32 chars. Never reused across rotations.
    ("secret_salt", sa.String(length=64)),
)


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    if not inspector.has_table(_TABLE):
        # The table belongs to the harness core revision. If it is absent this
        # database has not reached that point, and adding columns to nothing
        # would fail — skipping keeps the revision safe to run anywhere.
        return

    existing = {column["name"] for column in inspector.get_columns(_TABLE)}
    for name, column_type in _COLUMNS:
        if name not in existing:
            op.add_column(_TABLE, sa.Column(name, column_type, nullable=True))
    if "last_used_at" not in existing:
        op.add_column(
            _TABLE,
            sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True),
        )


def downgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    if not inspector.has_table(_TABLE):
        return

    existing = {column["name"] for column in inspector.get_columns(_TABLE)}
    for name in ("last_used_at", "secret_salt", "secret_hash"):
        if name in existing:
            op.drop_column(_TABLE, name)
