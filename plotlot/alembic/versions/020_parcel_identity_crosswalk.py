"""Add parcel_aliases, external_records, and report_cache.parcel_key.

Revision ID: 020_parcel_identity
Revises: 019_dim_standards_clerk_org
Create Date: 2026-08-26

Stops the address text being the primary identity of a parcel.

The report cache keyed on normalised address alone, so "1233 Hueneme Street"
and "1233 Hueneme St" were two parcels: two pipeline runs, two cached reports,
and — because comps, terrain and extraction are not perfectly deterministic —
potentially two different answers for one piece of ground. ``parcel_aliases``
records which spellings resolved to which parcel so the second spelling lands on
the first one's report; ``report_cache.parcel_key`` is what it lands on.

``external_records`` is the same problem at the integration boundary. A customer
system sends its own identifier and expects to correlate the result with the
record it sent; without a crosswalk its only correlation key is the address it
sent, which is the identity that does not survive a reformat.

Purely additive: two standalone tables with no foreign keys, plus one NULLABLE
column on an existing cache table whose rows expire within 24 hours anyway. No
existing row is read, rewritten, or invalidated by this migration.

**This database is shared with MLflow.** Every object here is named and created
explicitly. Never run ``alembic revision --autogenerate`` against it — autogenerate
compares the metadata to the whole schema and would emit drops for MLflow's ~40
tables, which this project's metadata knows nothing about.

Idempotent, following 017: each object is guarded so the revision is correct
against a database where it may already exist and against a fresh one.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "020_parcel_identity"
down_revision: Union[str, None] = "019_dim_standards_clerk_org"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())

    if not inspector.has_table("parcel_aliases"):
        op.create_table(
            "parcel_aliases",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("workspace_id", sa.String(length=36), nullable=True),
            sa.Column("address_normalized", sa.String(length=500), nullable=False),
            sa.Column("address_raw", sa.String(length=500), nullable=False),
            sa.Column("parcel_key", sa.String(length=200), nullable=False),
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                server_default=sa.text("now()"),
                nullable=True,
            ),
            sa.Column(
                "last_seen_at",
                sa.DateTime(timezone=True),
                server_default=sa.text("now()"),
                nullable=True,
            ),
            sa.UniqueConstraint(
                "workspace_id",
                "address_normalized",
                name="uq_parcel_alias_tenant_address",
            ),
        )
        op.create_index(op.f("ix_parcel_aliases_workspace_id"), "parcel_aliases", ["workspace_id"])
        op.create_index(op.f("ix_parcel_aliases_parcel_key"), "parcel_aliases", ["parcel_key"])

    if not inspector.has_table("external_records"):
        op.create_table(
            "external_records",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("workspace_id", sa.String(length=36), nullable=True),
            sa.Column("external_key", sa.String(length=300), nullable=False),
            sa.Column("source_system", sa.String(length=100), nullable=False),
            sa.Column("external_id", sa.String(length=200), nullable=False),
            sa.Column("parcel_key", sa.String(length=200), nullable=False),
            sa.Column("source_address", sa.String(length=500), nullable=True),
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                server_default=sa.text("now()"),
                nullable=True,
            ),
            sa.Column(
                "updated_at",
                sa.DateTime(timezone=True),
                server_default=sa.text("now()"),
                nullable=True,
            ),
            sa.UniqueConstraint(
                "workspace_id",
                "external_key",
                name="uq_external_record_tenant_key",
            ),
        )
        op.create_index(
            op.f("ix_external_records_workspace_id"), "external_records", ["workspace_id"]
        )
        op.create_index(op.f("ix_external_records_parcel_key"), "external_records", ["parcel_key"])

    if inspector.has_table("report_cache"):
        columns = {col["name"] for col in inspector.get_columns("report_cache")}
        if "parcel_key" not in columns:
            # Nullable with no backfill. Existing rows genuinely have no known
            # parcel — inferring one from their cached report would assert an
            # identity nobody resolved — and they expire within the 24h TTL.
            op.add_column(
                "report_cache",
                sa.Column("parcel_key", sa.String(length=200), nullable=True),
            )
            op.create_index(op.f("ix_report_cache_parcel_key"), "report_cache", ["parcel_key"])


def downgrade() -> None:
    inspector = sa.inspect(op.get_bind())

    if inspector.has_table("report_cache"):
        columns = {col["name"] for col in inspector.get_columns("report_cache")}
        if "parcel_key" in columns:
            op.drop_index(op.f("ix_report_cache_parcel_key"), table_name="report_cache")
            op.drop_column("report_cache", "parcel_key")

    if inspector.has_table("external_records"):
        op.drop_index(op.f("ix_external_records_parcel_key"), table_name="external_records")
        op.drop_index(op.f("ix_external_records_workspace_id"), table_name="external_records")
        op.drop_table("external_records")

    if inspector.has_table("parcel_aliases"):
        op.drop_index(op.f("ix_parcel_aliases_parcel_key"), table_name="parcel_aliases")
        op.drop_index(op.f("ix_parcel_aliases_workspace_id"), table_name="parcel_aliases")
        op.drop_table("parcel_aliases")
