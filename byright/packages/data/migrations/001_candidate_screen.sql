-- New destination lineage, for an empty dedicated database/role namespace only.
-- Adapted from source 001_durable_tenant_storage.sql; payloads here are REDACTED PLAINTEXT.
CREATE ROLE byright_engine NOLOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE NOREPLICATION;
CREATE SCHEMA byright;
REVOKE ALL ON SCHEMA byright FROM PUBLIC;
GRANT USAGE ON SCHEMA byright TO byright_engine;

CREATE TABLE byright.engine_runs (
  tenant_id text NOT NULL CHECK (tenant_id <> ''),
  workspace_id text NOT NULL CHECK (workspace_id <> ''),
  analysis_id text NOT NULL CHECK (analysis_id <> ''),
  run_id text NOT NULL CHECK (run_id <> ''),
  host_run_id text NOT NULL CHECK (host_run_id <> ''),
  PRIMARY KEY (tenant_id, workspace_id, analysis_id, run_id),
  UNIQUE (tenant_id, workspace_id, run_id),
  UNIQUE (tenant_id, workspace_id, host_run_id)
);
CREATE TABLE byright.engine_revisions (
  tenant_id text NOT NULL,
  workspace_id text NOT NULL,
  analysis_id text NOT NULL,
  run_id text NOT NULL,
  revision integer NOT NULL CHECK (revision > 0),
  actor_id text NOT NULL CHECK (actor_id <> ''),
  idempotency_key text NOT NULL CHECK (idempotency_key <> ''),
  format_version integer NOT NULL DEFAULT 1 CHECK (format_version = 1),
  screen jsonb NOT NULL CHECK (jsonb_typeof(screen) = 'object'),
  payload_sha256 text NOT NULL CHECK (payload_sha256 ~ '^[0-9a-f]{64}$'),
  created_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (tenant_id, workspace_id, analysis_id, run_id, revision),
  -- Only operation in this table is append-candidate-screen.
  UNIQUE (tenant_id, workspace_id, analysis_id, idempotency_key),
  FOREIGN KEY (tenant_id, workspace_id, analysis_id, run_id)
    REFERENCES byright.engine_runs (tenant_id, workspace_id, analysis_id, run_id)
);
CREATE FUNCTION byright.reject_immutable_mutation() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  RAISE EXCEPTION 'immutable_record';
END;
$$;
DO $$
DECLARE tbl text;
BEGIN
  FOREACH tbl IN ARRAY ARRAY['engine_runs','engine_revisions'] LOOP
    EXECUTE format('ALTER TABLE byright.%I ENABLE ROW LEVEL SECURITY', tbl);
    EXECUTE format('ALTER TABLE byright.%I FORCE ROW LEVEL SECURITY', tbl);
    EXECUTE format(
      'CREATE POLICY scope_isolation ON byright.%I FOR ALL TO byright_engine USING (
         tenant_id = nullif(current_setting(''app.tenant_id'',true),'''') AND
         workspace_id = nullif(current_setting(''app.workspace_id'',true),'''')
       )', tbl);
    -- The USING predicate also supplies WITH CHECK when no separate WITH CHECK is specified.
    EXECUTE format('CREATE TRIGGER immutable BEFORE UPDATE OR DELETE ON byright.%I
      FOR EACH ROW EXECUTE FUNCTION byright.reject_immutable_mutation()', tbl);
    EXECUTE format('GRANT SELECT, INSERT ON byright.%I TO byright_engine', tbl);
  END LOOP;
END;
$$;
