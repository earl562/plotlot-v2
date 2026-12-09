"""Private, scoped comp packet admission. No import grants, approvals, or backfill."""

from alembic import op

revision = "018_deal_decision_revisions"
down_revision = "017_identity_screen_starts"
branch_labels = None
depends_on = None

TABLES = ("deal_records", "deal_qualifications", "deal_citations", "deal_revisions")


def upgrade() -> None:
    # A start reservation is not the engine's result. The application pins the hash from
    # the restricted engine read; this key independently prevents transplanting the run.
    op.execute("""ALTER TABLE plotlot.identity_screen_starts ADD CONSTRAINT deal_start_coordinate
        UNIQUE (workspace_id, analysis_id, tenant_id, engine_run_id)""")
    coordinate = """
        workspace_id varchar(36) NOT NULL, analysis_id varchar(36) NOT NULL,
        tenant_id varchar(80) NOT NULL, engine_run_id uuid NOT NULL,
        root_sha char(64) NOT NULL CHECK(root_sha ~ '^[0-9a-f]{64}$'),
        FOREIGN KEY(workspace_id,analysis_id,tenant_id,engine_run_id)
          REFERENCES plotlot.identity_screen_starts(workspace_id,analysis_id,tenant_id,engine_run_id)
    """
    op.execute(f"""CREATE TABLE plotlot.deal_records (
        {coordinate}, sha char(64) NOT NULL CHECK(sha ~ '^[0-9a-f]{{64}}$'),
        payload jsonb CHECK(payload IS NULL OR
            (jsonb_typeof(payload)='object' AND octet_length(payload::text)<=131072)),
        snapshot_id varchar(120) NOT NULL, snapshot_sha char(64) NOT NULL
          CHECK(snapshot_sha ~ '^[0-9a-f]{{64}}$'),
        snapshot_version varchar(240) NOT NULL CHECK(length(snapshot_version)>0),
        rights_ref varchar(120) NOT NULL CHECK(length(trim(rights_ref))>0),
        purpose text NOT NULL CHECK(purpose='internal-comp-review'),
        valid_from timestamptz NOT NULL, valid_until timestamptz NOT NULL,
        revoked_at timestamptz, CHECK(valid_until>valid_from),
        PRIMARY KEY(workspace_id,analysis_id,engine_run_id,root_sha,sha),
        FOREIGN KEY(workspace_id,snapshot_id) REFERENCES plotlot.raw_snapshots(tenant_id,snapshot_id),
        CHECK(payload IS NOT NULL OR sha=snapshot_sha)
    )""")
    op.execute(f"""CREATE TABLE plotlot.deal_qualifications (
        {coordinate}, qualification_id uuid NOT NULL,
        user_id varchar(255) NOT NULL, clerk_org varchar(255) NOT NULL,
        credential_ref varchar(120) NOT NULL CHECK(length(trim(credential_ref))>0),
        purpose text NOT NULL CHECK(purpose='exhaustive-comp-review'),
        valid_from timestamptz NOT NULL, valid_until timestamptz NOT NULL,
        revoked_at timestamptz, CHECK(valid_until>valid_from),
        PRIMARY KEY(workspace_id,analysis_id,engine_run_id,root_sha,qualification_id)
    )""")
    op.execute(f"""CREATE TABLE plotlot.deal_citations (
        {coordinate}, record_sha char(64) NOT NULL, source_sha char(64) NOT NULL,
        purpose varchar(32) NOT NULL, effective_on date NOT NULL, as_of date NOT NULL,
        rights_sha char(64) NOT NULL CHECK(rights_sha ~ '^[0-9a-f]{{64}}$'),
        provenance_root char(64) NOT NULL CHECK(provenance_root ~ '^[0-9a-f]{{64}}$'),
        valid_from timestamptz NOT NULL,valid_until timestamptz NOT NULL CHECK(valid_until>valid_from),
        revoked_at timestamptz,
        PRIMARY KEY(workspace_id,analysis_id,engine_run_id,root_sha,record_sha,source_sha,purpose,effective_on,as_of),
        FOREIGN KEY(workspace_id,analysis_id,engine_run_id,root_sha,source_sha)
          REFERENCES plotlot.deal_records(workspace_id,analysis_id,engine_run_id,root_sha,sha),
        FOREIGN KEY(workspace_id,analysis_id,engine_run_id,root_sha,record_sha)
          REFERENCES plotlot.deal_records(workspace_id,analysis_id,engine_run_id,root_sha,sha)
    )""")
    op.execute(f"""CREATE TABLE plotlot.deal_revisions (
        {coordinate}, revision integer NOT NULL CHECK(revision>=2), sha char(64) NOT NULL
          CHECK(sha ~ '^[0-9a-f]{{64}}$'), parent_sha char(64) NOT NULL,
        packet_sha char(64) NOT NULL, closure_sha char(64) NOT NULL CHECK(closure_sha ~ '^[0-9a-f]{{64}}$'),
        section_closures jsonb NOT NULL CHECK(jsonb_typeof(section_closures)='object'),
        internal_output jsonb NOT NULL CHECK(jsonb_typeof(internal_output)='object' AND octet_length(internal_output::text)<=131072),
        output_sha char(64) NOT NULL CHECK(output_sha ~ '^[0-9a-f]{{64}}$'),
        op text NOT NULL, principal varchar(255) NOT NULL,
        idempotency_key uuid NOT NULL, qualification_id uuid, created_at timestamptz NOT NULL
          DEFAULT clock_timestamp(),
        PRIMARY KEY(workspace_id,analysis_id,revision), UNIQUE(workspace_id,idempotency_key),
        UNIQUE(workspace_id,analysis_id,sha),
        CHECK((op='packet-recorded' AND qualification_id IS NULL)
           OR (op='packet-approved' AND qualification_id IS NOT NULL AND revision>2)),
        CHECK(parent_sha ~ '^[0-9a-f]{{64}}$' AND (revision<>2 OR parent_sha=root_sha)),
        FOREIGN KEY(workspace_id,analysis_id,engine_run_id,root_sha,packet_sha)
          REFERENCES plotlot.deal_records(workspace_id,analysis_id,engine_run_id,root_sha,sha),
        FOREIGN KEY(workspace_id,analysis_id,engine_run_id,root_sha,qualification_id)
          REFERENCES plotlot.deal_qualifications(workspace_id,analysis_id,engine_run_id,root_sha,qualification_id)
    )""")
    for table in TABLES:
        op.execute(f"ALTER TABLE plotlot.{table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE plotlot.{table} FORCE ROW LEVEL SECURITY")
        op.execute(f"""CREATE POLICY tenant_isolation ON plotlot.{table}
            USING (workspace_id=current_setting('app.tenant_id',true))
            WITH CHECK (workspace_id=current_setting('app.tenant_id',true))""")
        op.execute(f"REVOKE ALL ON plotlot.{table} FROM PUBLIC, plotlot_app")
    op.execute("GRANT SELECT,INSERT ON plotlot.deal_revisions TO plotlot_app")
    op.execute("""CREATE FUNCTION plotlot.check_deal_successor() RETURNS trigger LANGUAGE plpgsql
        SET search_path=pg_catalog AS $$ BEGIN
        IF NEW.revision>2 AND NOT EXISTS(
          SELECT 1 FROM plotlot.deal_revisions p WHERE p.workspace_id=NEW.workspace_id AND
            p.analysis_id=NEW.analysis_id AND p.tenant_id=NEW.tenant_id AND p.engine_run_id=NEW.engine_run_id AND
            p.root_sha=NEW.root_sha AND p.revision=NEW.revision-1 AND p.sha=NEW.parent_sha AND
            (NEW.op<>'packet-approved' OR (p.op='packet-recorded' AND p.packet_sha=NEW.packet_sha AND
             p.closure_sha=NEW.closure_sha AND p.section_closures=NEW.section_closures))) THEN
          RAISE EXCEPTION 'invalid successor' USING ERRCODE='23514'; END IF;
        RETURN NEW; END $$""")
    op.execute("""CREATE TRIGGER deal_successor BEFORE INSERT ON plotlot.deal_revisions
        FOR EACH ROW EXECUTE FUNCTION plotlot.check_deal_successor()""")
    op.execute("""CREATE TRIGGER immutable_decisions BEFORE UPDATE OR DELETE ON plotlot.deal_revisions
        FOR EACH ROW EXECUTE FUNCTION plotlot.reject_immutable_mutation()""")
    # A grant/record cannot be substituted after approval. Revocation is one-way;
    # a replacement with different terms must not resurrect an approval.
    op.execute("""CREATE FUNCTION plotlot.revoke_deal_authority_only() RETURNS trigger
        LANGUAGE plpgsql SET search_path=pg_catalog AS $$ BEGIN
        IF TG_OP='UPDATE' AND OLD.revoked_at IS NULL AND NEW.revoked_at IS NOT NULL
           AND (to_jsonb(OLD)-'revoked_at')=(to_jsonb(NEW)-'revoked_at') THEN RETURN NEW; END IF;
        RAISE EXCEPTION 'immutable_deal_authority'; END $$""")
    for table in TABLES[:-1]:
        op.execute(f"""CREATE TRIGGER revoke_only BEFORE UPDATE OR DELETE ON plotlot.{table}
            FOR EACH ROW EXECUTE FUNCTION plotlot.revoke_deal_authority_only()""")
    # Lock exact rights+snapshots with the provisioner's privileges; the restricted runtime
    # cannot UPDATE either. No caller-supplied workspace, role, SQL, or alternate search path.
    op.execute("""CREATE FUNCTION plotlot.lock_deal_records(a text,t text,r uuid,h text,refs text[])
        RETURNS TABLE(sha text, payload jsonb, snapshot_sha text, snapshot_version text, rights_ref text)
        LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog AS $$
        SELECT d.sha::text,d.payload,d.snapshot_sha::text,d.snapshot_version::text,d.rights_ref::text
        FROM plotlot.deal_records d
        JOIN plotlot.raw_snapshots s ON s.tenant_id=d.workspace_id AND s.snapshot_id=d.snapshot_id
          AND s.content_sha256=d.snapshot_sha AND s.object_version_id=d.snapshot_version
        WHERE d.workspace_id=current_setting('app.tenant_id',true) AND d.analysis_id=a
          AND d.tenant_id=t AND d.engine_run_id=r AND d.root_sha=h AND d.sha=ANY(refs)
          AND cardinality(refs) BETWEEN 1 AND 128 AND d.revoked_at IS NULL
          AND d.valid_from<=clock_timestamp() AND d.valid_until>clock_timestamp()
          AND s.lifecycle_state='ACTIVE' AND (s.legal_hold OR s.retain_until>clock_timestamp())
        ORDER BY d.sha FOR SHARE OF d,s $$""")
    op.execute("""CREATE FUNCTION plotlot.lock_deal_qualification(a text,t text,r uuid,h text,
        u text,o text,q uuid) RETURNS TABLE(id uuid)
        LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog AS $$
        SELECT g.qualification_id FROM plotlot.deal_qualifications g JOIN public.workspace_members m
          ON m.workspace_id=g.workspace_id AND m.user_id=g.user_id AND m.clerk_organization_id=g.clerk_org
        WHERE g.workspace_id=current_setting('app.tenant_id',true) AND g.analysis_id=a
          AND g.tenant_id=t AND g.engine_run_id=r AND g.root_sha=h AND g.user_id=u AND g.clerk_org=o
          AND m.role IN ('reviewer','admin','owner')
          AND g.revoked_at IS NULL AND g.valid_from<=clock_timestamp() AND g.valid_until>clock_timestamp()
          AND (q IS NULL OR g.qualification_id=q) ORDER BY g.qualification_id LIMIT 1 FOR SHARE OF g,m $$""")
    op.execute("""CREATE FUNCTION plotlot.lock_deal_citations(a text,t text,r uuid,h text,refs text[],d date)
        RETURNS TABLE(record_sha text,source_sha text,purpose text,effective_on text,as_of text,
           rights_sha text,provenance_root text)
        LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog AS $$
        SELECT c.record_sha::text,c.source_sha::text,c.purpose::text,to_char(c.effective_on,'YYYY-MM-DD'),
          to_char(c.as_of,'YYYY-MM-DD'),c.rights_sha::text,c.provenance_root::text FROM plotlot.deal_citations c
        WHERE c.workspace_id=current_setting('app.tenant_id',true) AND c.analysis_id=a AND c.tenant_id=t
          AND c.engine_run_id=r AND c.root_sha=h AND c.as_of=d AND c.record_sha=ANY(refs)
          AND c.source_sha=ANY(refs) AND cardinality(refs) BETWEEN 1 AND 128 AND c.revoked_at IS NULL
          AND c.valid_from<=clock_timestamp() AND c.valid_until>clock_timestamp()
        ORDER BY c.record_sha,c.source_sha,c.purpose,c.effective_on LIMIT 257 FOR SHARE OF c $$""")
    for function in ("lock_deal_records", "lock_deal_qualification", "lock_deal_citations"):
        op.execute(f"REVOKE ALL ON FUNCTION plotlot.{function} FROM PUBLIC")
        op.execute(f"GRANT EXECUTE ON FUNCTION plotlot.{function} TO plotlot_app")


def downgrade() -> None:
    # Roll back safely by disabling the feature; destructive schema rollback is empty-only.
    # A forced-RLS owner without BYPASSRLS must not mistake an invisible populated table
    # for an empty one. With row_security=off PostgreSQL raises rather than filtering it.
    op.execute("SET LOCAL row_security = off")
    op.execute(
        "LOCK TABLE plotlot.deal_revisions, plotlot.deal_records, plotlot.deal_qualifications, plotlot.deal_citations IN ACCESS EXCLUSIVE MODE"
    )
    op.execute("""DO $$ BEGIN IF EXISTS (SELECT 1 FROM plotlot.deal_revisions)
        OR EXISTS (SELECT 1 FROM plotlot.deal_records)
        OR EXISTS (SELECT 1 FROM plotlot.deal_qualifications)
        THEN RAISE EXCEPTION 'populated decision schema; disable instead'; END IF; END $$""")
    op.execute("DROP FUNCTION plotlot.lock_deal_qualification")
    op.execute("DROP FUNCTION plotlot.lock_deal_records")
    op.execute("DROP FUNCTION plotlot.lock_deal_citations")
    for table in reversed(TABLES):
        op.execute(f"DROP TABLE plotlot.{table}")
    op.execute("DROP FUNCTION plotlot.revoke_deal_authority_only")
    op.execute("DROP FUNCTION plotlot.check_deal_successor")
    op.execute("ALTER TABLE plotlot.identity_screen_starts DROP CONSTRAINT deal_start_coordinate")
