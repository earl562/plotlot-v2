"""Real host fixtures and independent, restricted-role checks for the browser journey."""

from contextlib import closing
from hashlib import sha256
from urllib.parse import urlsplit
from uuid import UUID, uuid4

import psycopg2
from pydantic import BaseModel, ConfigDict, Field
from tests.security.owned_workspace_postgres import OwnedDatabase

WORKSPACE = "10000000-0000-4000-8000-000000000001"
PROJECT = "20000000-0000-4000-8000-000000000002"
SITE = "30000000-0000-4000-8000-000000000003"
ANALYSIS = "40000000-0000-4000-8000-000000000004"
ORG = "tenant-a"


class BrowserReceipt(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    revision: int
    run_id: str = Field(
        pattern=r"^engrun_[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$"
    )
    payload_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    browser_posts: int


class StartedReceipt(BrowserReceipt):
    analysis_id: str
    pricing_status: str
    release_status: str
    recovered_same_receipt: bool


def seed_owned_workspace(db: OwnedDatabase, engine_url: str) -> None:
    target = urlsplit(engine_url)
    assert (
        target.hostname == "127.0.0.1"
        and target.port not in {None, 55432, urlsplit(db.app_url).port}
        and target.username == "r8_host_engine"
        and target.path == "/byright_verify"
        and not target.query
        and not target.fragment
    ), "Refusing non-isolated engine target"
    db.migrate("head")
    with closing(psycopg2.connect(db.admin_url)) as conn, conn, conn.cursor() as cur:
        cur.execute("INSERT INTO workspaces(id,name) VALUES (%s,'Field office')", (WORKSPACE,))
        for sub, role in [
            ("tenant-a-analyst", "analyst"),
            ("tenant-a-viewer", "viewer"),
            ("tenant-a-reviewer", "reviewer"),
        ]:
            cur.execute(
                """INSERT INTO workspace_members(id,workspace_id,user_id,role,clerk_organization_id)
                VALUES (%s,%s,%s,%s,%s)""",
                (str(uuid4()), WORKSPACE, sub, role, ORG),
            )
        cur.execute(
            "INSERT INTO projects(id,workspace_id,name) VALUES (%s,%s,'Synthetic')",
            (PROJECT, WORKSPACE),
        )
        cur.execute(
            """INSERT INTO sites(id,workspace_id,project_id,address,parcel_id,facts_json)
            VALUES (%s,%s,%s,'101 Synthetic Way','99999999999999999',
            '{"county":"palm-beach","municipality":"West Palm Beach"}')""",
            (SITE, WORKSPACE, PROJECT),
        )
        cur.execute(
            """INSERT INTO analyses(id,workspace_id,project_id,site_id,name,skill_name,metadata_json)
            VALUES (%s,%s,%s,%s,'Cypress test parcel','identity',
            '{"development_program_id":"synthetic-plan","acquisition_profile":
              {"buyer_kind":"private-investor","strategy":"hold","target_margin_basis_points":1200}}')""",
            (ANALYSIS, WORKSPACE, PROJECT, SITE),
        )


def seed_map_subject(db: OwnedDatabase) -> None:
    """Separate read-only, public parcel; never replace the original identity-run site."""
    site = str(uuid4())
    with closing(psycopg2.connect(db.admin_url)) as conn, conn, conn.cursor() as cur:
        cur.execute(
            """INSERT INTO sites(id,workspace_id,project_id,address,parcel_id,facts_json)
            VALUES (%s,%s,%s,'Public map control','00504406','{"county":"Mecklenburg","state":"NC"}')""",
            (site, WORKSPACE, PROJECT),
        )
        cur.execute(
            """INSERT INTO analyses(id,workspace_id,project_id,site_id,name,skill_name,metadata_json)
            VALUES (%s,%s,%s,%s,'Public split-boundary control','identity','{}')""",
            (str(uuid4()), WORKSPACE, PROJECT, site),
        )


def assert_durable(db: OwnedDatabase, engine_url: str, receipt: BrowserReceipt) -> None:
    assert receipt.revision == 1
    run = str(UUID(receipt.run_id.removeprefix("engrun_")))
    with closing(psycopg2.connect(db.app_url)) as conn, conn.cursor() as cur:
        cur.execute("SELECT current_user, set_config('app.tenant_id',%s,true)", (WORKSPACE,))
        assert cur.fetchone() == ("plotlot_app", WORKSPACE)
        cur.execute(
            """SELECT engine_run_id::text FROM plotlot.identity_screen_starts
            WHERE analysis_id=%s""",
            (ANALYSIS,),
        )
        assert cur.fetchall() == [(run,)], "The host must contain exactly one matching reservation"
    with closing(psycopg2.connect(engine_url)) as conn, conn.cursor() as cur:
        cur.execute("SET LOCAL ROLE byright_engine")
        cur.execute(
            """SELECT set_config('app.tenant_id',%s,true),set_config('app.workspace_id',%s,true)""",
            ("tenant_" + sha256(ORG.encode()).hexdigest(), "workspace_" + WORKSPACE),
        )
        cur.execute(
            """SELECT run_id,revision,payload_sha256,screen->>'code',screen->>'pricingStatus',
                parcel_attempt->>'mode',parcel_attempt->>'outcome' FROM byright.engine_revisions
                WHERE analysis_id=%s""",
            ("analysis_" + ANALYSIS,),
        )
        assert cur.fetchall() == [
            (
                receipt.run_id,
                1,
                receipt.payload_sha256,
                "identity-unavailable",
                "unpriced",
                "disabled",
                "not-attempted",
            )
        ], "The restricted engine must contain exactly one matching disabled-source revision"
