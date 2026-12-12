-- Exercise the storage contracts in a transaction on CI's disposable database.
BEGIN;

INSERT INTO district_dimensional_standards
    (municipality, county, state, district_code, max_density_units_per_acre, source_section_id)
VALUES ('Fixture Town', 'Fixture', 'FL', 'R-FIX', 4, 'fixture-section');

INSERT INTO ingestion_checkpoints (batch_id, municipality_key, state, status)
VALUES ('fixture-batch', 'fixture-town', 'FL', 'running');
INSERT INTO ingestion_checkpoints (batch_id, municipality_key, state, status, chunks_stored)
VALUES ('fixture-batch', 'fixture-town', 'FL', 'complete', 8)
ON CONFLICT ON CONSTRAINT uq_checkpoint_batch_muni DO UPDATE
SET status = excluded.status, chunks_stored = excluded.chunks_stored;

DO $check$
BEGIN
    IF (SELECT count(*) FROM ingestion_checkpoints
        WHERE batch_id = 'fixture-batch' AND municipality_key = 'fixture-town'
          AND status = 'complete' AND chunks_stored = 8) <> 1 THEN
        RAISE EXCEPTION 'Checkpoint resume did not update the original batch row';
    END IF;
    BEGIN
        INSERT INTO district_dimensional_standards
            (municipality, county, state, district_code, source_section_id)
        VALUES ('Fixture Town', 'Fixture', 'FL', 'R-FIX', 'unrelated');
        RAISE EXCEPTION 'Duplicate dimensional standard was accepted';
    EXCEPTION WHEN unique_violation THEN
        NULL;
    END;
END;
$check$;

SET LOCAL ROLE plotlot_app;
INSERT INTO county_schemas (county_key, state, field_mapping)
VALUES ('fixture', 'FL', '{"parcel_id": "FOLIO"}'::jsonb)
ON CONFLICT (county_key) DO UPDATE SET field_mapping = excluded.field_mapping;

DO $check$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM district_dimensional_standards
        WHERE municipality = 'Fixture Town' AND district_code = 'R-FIX'
          AND verification_status = 'unverified' AND max_density_units_per_acre = 4
    ) THEN
        RAISE EXCEPTION 'A new zoning row must be readable without being deemed verified';
    END IF;
    IF NOT EXISTS (
        SELECT 1 FROM county_schemas WHERE county_key = 'fixture'
          AND field_mapping->>'parcel_id' = 'FOLIO' AND ttl_hours = 168
    ) THEN
        RAISE EXCEPTION 'The county map or default cache TTL did not round-trip';
    END IF;
END;
$check$;

ROLLBACK;
