-- Historical v1 rows have no attempt. The inherited immutable trigger, grants and forced
-- tenant/workspace row policies apply to these columns in the original revision transaction.
ALTER TABLE byright.engine_revisions
  ADD COLUMN parcel_attempt_required boolean NOT NULL DEFAULT false,
  ADD COLUMN parcel_attempt jsonb,
  ADD COLUMN attempt_sha256 text,
  ADD CONSTRAINT parcel_attempt_pair CHECK (
    (NOT parcel_attempt_required AND parcel_attempt IS NULL AND attempt_sha256 IS NULL)
    OR (parcel_attempt_required AND parcel_attempt IS NOT NULL AND jsonb_typeof(parcel_attempt) = 'object'
        AND attempt_sha256 IS NOT NULL AND attempt_sha256 ~ '^[0-9a-f]{64}$')
  );
