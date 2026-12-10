import assert from "node:assert/strict"
import { createHash } from "node:crypto"
import { readFile } from "node:fs/promises"
import { candidateScreenV1 } from "@byright/domain"
import { migrateCandidateScreenStore } from "@byright/data/candidate-screen-store"
import { analyzeDevelopmentOpportunity } from "../../workflows/dist/development-opportunity.js"
import { command, given } from "../../workflows/tests/synthetic-opportunity.ts"

// Create a populated v1 database using its unchanged SQL. Refuse version registration once
// to prove that the v2 ALTER and migration history roll back as a unit, then upgrade normally.
export async function upgradePopulatedV1(admin) {
  const v1 = await readFile(
    new URL("../migrations/001_candidate_screen.sql", import.meta.url),
    "utf8",
  )
  await admin.query(v1)
  await admin.query(
    "CREATE SCHEMA byright_migration; CREATE TABLE byright_migration.versions(version integer PRIMARY KEY,checksum text NOT NULL, CONSTRAINT reject_v2 CHECK(version=1))",
  )
  const sha = (text) => createHash("sha256").update(text).digest("hex")
  await admin.query("INSERT INTO byright_migration.versions VALUES(1,$1)", [sha(v1)])
  const screen = candidateScreenV1.parse(
    await analyzeDevelopmentOpportunity(command, given().ports),
  )
  const canonical = JSON.stringify(screen)
  await admin.query(
    "INSERT INTO byright.engine_runs VALUES('legacy','legacy','legacy','legacy','legacy')",
  )
  await admin.query(
    "INSERT INTO byright.engine_revisions(tenant_id,workspace_id,analysis_id,run_id,revision,actor_id,idempotency_key,screen,payload_sha256) VALUES('legacy','legacy','legacy','legacy',1,'legacy','legacy',$1,$2)",
    [canonical, sha(canonical)],
  )
  await assert.rejects(migrateCandidateScreenStore(admin), { code: "23514" })
  assert.equal(
    (
      await admin.query(
        "SELECT column_name FROM information_schema.columns WHERE table_schema='byright' AND table_name='engine_revisions' AND column_name='parcel_attempt'",
      )
    ).rowCount,
    0,
  )
  await admin.query("ALTER TABLE byright_migration.versions DROP CONSTRAINT reject_v2")
  await migrateCandidateScreenStore(admin)
  assert.deepEqual(
    (await admin.query("SELECT version FROM byright_migration.versions ORDER BY version")).rows,
    [{ version: 1 }, { version: 2 }],
  )
  const row = (
    await admin.query(
      "SELECT parcel_attempt_required,parcel_attempt,attempt_sha256,payload_sha256,screen FROM byright.engine_revisions WHERE run_id='legacy'",
    )
  ).rows[0]
  assert.deepEqual(row, {
    parcel_attempt_required: false,
    parcel_attempt: null,
    attempt_sha256: null,
    payload_sha256: sha(canonical),
    screen,
  })
  return { ok: true, revision: 1, payloadSha256: sha(canonical), screen }
}
