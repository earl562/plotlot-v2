"""Create the shared zoning reference, county mapping and ingestion tables.

Revision ID: 016_parcel_reference_tables
Revises: 015_leased_jobs_outbox

These tables hold public-source metadata and ingestion progress, not deal records.
Existing unmanaged tables must be reconciled explicitly rather than silently adopted.
"""

from alembic import op

revision = "016_parcel_reference_tables"
down_revision = "015_leased_jobs_outbox"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """CREATE TABLE public.district_dimensional_standards (
            id serial PRIMARY KEY,
            municipality varchar(200) NOT NULL,
            county varchar(100) NOT NULL,
            state varchar(2),
            district_code varchar(40) NOT NULL,
            min_lot_area_sqft double precision,
            min_lot_width_ft double precision,
            setback_front_ft double precision,
            setback_side_ft double precision,
            setback_rear_ft double precision,
            max_height_ft double precision,
            max_lot_coverage_pct double precision,
            far double precision,
            max_density_units_per_acre double precision,
            source_section_id varchar(300) NOT NULL DEFAULT '',
            source_url text,
            extracted_at timestamptz DEFAULT now(),
            verification_status varchar(20) DEFAULT 'unverified',
            created_at timestamptz DEFAULT now(),
            updated_at timestamptz DEFAULT now(),
            CONSTRAINT uq_district_dimensional_standard UNIQUE (municipality, district_code)
        )"""
    )
    for column in ("municipality", "county", "district_code", "verification_status"):
        op.create_index(
            f"ix_district_dimensional_standards_{column}",
            "district_dimensional_standards",
            [column],
            schema="public",
        )

    op.execute(
        """CREATE TABLE public.county_schemas (
            county_key varchar(200) PRIMARY KEY,
            state varchar(2) NOT NULL,
            parcels_dataset jsonb,
            zoning_dataset jsonb,
            field_mapping jsonb,
            ttl_hours integer NOT NULL DEFAULT 168,
            last_verified timestamptz NOT NULL DEFAULT now(),
            created_at timestamptz DEFAULT now(),
            updated_at timestamptz DEFAULT now()
        )"""
    )
    op.create_index("ix_county_schemas_state", "county_schemas", ["state"], schema="public")

    op.execute(
        """CREATE TABLE public.ingestion_checkpoints (
            id serial PRIMARY KEY,
            batch_id varchar(50) NOT NULL,
            municipality_key varchar(100) NOT NULL,
            state varchar(2) NOT NULL,
            status varchar(20) NOT NULL DEFAULT 'pending',
            chunks_stored integer NOT NULL DEFAULT 0,
            error_message text,
            started_at timestamptz,
            completed_at timestamptz,
            created_at timestamptz DEFAULT now(),
            CONSTRAINT uq_checkpoint_batch_muni UNIQUE (batch_id, municipality_key)
        )"""
    )
    op.create_index(
        "ix_ingestion_checkpoints_batch_id", "ingestion_checkpoints", ["batch_id"], schema="public"
    )

    # Application queries can read standards. Only the ingestion owner publishes them.
    op.execute("GRANT SELECT ON public.district_dimensional_standards TO plotlot_app")
    op.execute("GRANT SELECT, INSERT, UPDATE ON public.county_schemas TO plotlot_app")
    op.execute("GRANT SELECT, INSERT, UPDATE ON public.ingestion_checkpoints TO plotlot_app")
    op.execute("GRANT USAGE, SELECT ON SEQUENCE public.ingestion_checkpoints_id_seq TO plotlot_app")


def downgrade() -> None:
    op.drop_table("ingestion_checkpoints", schema="public")
    op.drop_table("county_schemas", schema="public")
    op.drop_table("district_dimensional_standards", schema="public")
