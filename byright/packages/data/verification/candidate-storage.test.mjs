import assert from "node:assert/strict"
import { randomBytes } from "node:crypto"
import { test } from "node:test"
import { Pool } from "pg"
import { analyzeDevelopmentOpportunity } from "../../workflows/dist/development-opportunity.js"
import { command, given } from "../../workflows/tests/synthetic-opportunity.ts"
import { withOwnedPostgres } from "./owned-postgres.mjs"
import { verifyScopePolicies } from "./scope-policies.mjs"

const scope = {
  tenantId: "tenant_test",
  workspaceId: "workspace_test",
  analysisId: "analysis_test",
  runId: "run_test",
}
const write = {
  ...scope,
  actorId: command.actor.actor_id,
  hostRunId: command.host.host_run_id,
  idempotencyKey: command.host.idempotency_key,
  expectedRevision: 0,
}
const second = { ...write, idempotencyKey: "idem_second", expectedRevision: 1 }
const other = { ...scope, tenantId: "tenant_other" }
const wrongWorkspace = { ...scope, workspaceId: "workspace_other" }
const sqlState = (code) => (error) => error?.code === code
const options = { max: 4, idleTimeoutMillis: 1000, connectionTimeoutMillis: 4000 }

test("owned PostgreSQL: redacted R5 revisions survive restart without crossing scopes", async (t) => {
  // Imports are resolved before Docker; missing destination implementation is a failure, not a skip.
  const { CandidateScreenStore, migrateCandidateScreenStore } = await import(
    "@byright/data/candidate-screen-store"
  )
  const { recordCandidateScreen } = await import("../../workflows/dist/record-candidate-screen.js")
  const screen = await analyzeDevelopmentOpportunity(command, given().ports)
  const blocked = await analyzeDevelopmentOpportunity(command, given({ parcelRows: [] }).ports)
  assert.deepEqual(screen.candidateCounts, { land: 1, "finished-sale": 1 })
  assert.equal(blocked.code, "identity-unavailable")
  await withOwnedPostgres(async (config, restart) => {
    const password = randomBytes(32).toString("hex")
    let admin = new Pool({ ...config, ...options })
    let app = new Pool({ ...config, ...options, user: "screen_test", password })
    let store = new CandidateScreenStore(app)
    try {
      await t.test("serializes migration and detects a drifted migration checksum", async () => {
        await Promise.all([migrateCandidateScreenStore(admin), migrateCandidateScreenStore(admin)])
        const tx = await admin.connect()
        try {
          const original = (
            await tx.query("SELECT checksum FROM byright_migration.versions WHERE version=1")
          ).rows[0].checksum
          await tx.query(
            "UPDATE byright_migration.versions SET checksum=repeat('0',64) WHERE version=1",
          )
          await assert.rejects(migrateCandidateScreenStore(admin), /migration.*checksum/i)
          await tx.query("UPDATE byright_migration.versions SET checksum=$1 WHERE version=1", [
            original,
          ])
        } finally {
          tx.release()
        }
      })
      // Password is freshly generated hex, never caller input, logs, argv or a connection URL.
      await admin.query(
        `CREATE ROLE screen_test LOGIN NOSUPERUSER NOBYPASSRLS PASSWORD '${password}' IN ROLE byright_engine`,
      )
      await assert.rejects(new CandidateScreenStore(admin).append(write, screen), {
        code: "unsafe-role",
      })
      await t.test(
        "round-trips an actual R5 screen, serializes identical retries and concurrent scopes",
        async () => {
          const [first, replay] = await Promise.all([
            recordCandidateScreen({ operation: write, command }, given().ports, store),
            store.append(write, screen),
            store.append({ ...write, ...other }, blocked),
            store.append({ ...write, ...wrongWorkspace }, blocked),
          ])
          assert.deepEqual(first, replay)
          assert.equal(first.revision, 1)
          assert.deepEqual((await store.read(scope, 1)).screen, screen)
          assert.deepEqual((await store.read(other, 1)).screen, blocked)
          assert.deepEqual((await store.read(wrongWorkspace, 1)).screen, blocked)
          assert.equal(await store.read({ ...scope, workspaceId: "workspace_absent" }, 1), null)
        },
      )
      await t.test(
        "snapshots scope, operation and nested payload before waiting for a pooled client",
        async () => {
          const one = new Pool({ ...config, ...options, max: 1, user: "screen_test", password })
          const single = new CandidateScreenStore(one)
          try {
            const mutableScope = {
              ...write,
              analysisId: "binding",
              runId: "binding_run",
              hostRunId: "host_binding",
            }
            const expectedScope = { ...scope, analysisId: "binding", runId: "binding_run" }
            const changed = structuredClone(screen)
            const held = await one.connect()
            const pending = single.append(mutableScope, changed)
            mutableScope.workspaceId = "intruder"
            changed.candidateCounts.land = 0
            changed.salesAttempts[0].status = "rejected"
            held.release()
            await pending
            const heldAgain = await one.connect()
            const mutableRead = { ...expectedScope }
            const pendingRead = single.read(mutableRead, 1)
            mutableRead.workspaceId = "intruder"
            heldAgain.release()
            assert.deepEqual((await pendingRead).screen, screen)
            assert.equal(await single.read(mutableRead, 1), null)
          } finally {
            await one.end()
          }
        },
      )
      await t.test(
        "rejects stale writers and distinct intents without duplicating revisions",
        async () => {
          const attempts = await Promise.allSettled([
            store.append(second, blocked),
            store.append({ ...second, idempotencyKey: "idem_racer" }, blocked),
          ])
          const rejected = attempts.filter((r) => r.status === "rejected")
          assert.equal(rejected.length, 1)
          assert.equal(rejected[0].reason.code, "stale-revision")
          for (const [op, payload] of [
            [write, blocked],
            [{ ...write, expectedRevision: 1 }, screen],
            [{ ...write, actorId: "different_actor" }, screen],
            [{ ...write, runId: "different_run" }, screen],
            [{ ...write, hostRunId: "different_host_run" }, screen],
          ])
            await assert.rejects(store.append(op, payload), { code: "idempotency-conflict" })
          assert.equal((await store.append(write, screen)).revision, 1)
          assert.deepEqual((await store.read(scope, 2)).screen, blocked)
          await assert.rejects(
            store.append(
              {
                ...second,
                expectedRevision: 2,
                hostRunId: "different_host_run",
                idempotencyKey: "changed_host",
              },
              blocked,
            ),
            { code: "run-binding-conflict" },
          )
          assert.equal(await store.read(scope, 3), null)
        },
      )
      await t.test(
        "a host execution binds to exactly one engine run under concurrent new analysis IDs",
        async () => {
          const outcomes = await Promise.allSettled(
            ["one", "two"].map((suffix) =>
              store.append(
                {
                  ...write,
                  hostRunId: "one_host",
                  analysisId: "analysis_" + suffix,
                  runId: "engine_" + suffix,
                },
                screen,
              ),
            ),
          )
          assert.equal(outcomes.filter((r) => r.status === "fulfilled").length, 1)
          const denied = outcomes.find((r) => r.status === "rejected")
          assert.equal(denied?.reason.code, "run-binding-conflict")
        },
      )
      await t.test("does not leave a run behind if revision insertion fails", async () => {
        await admin.query(
          "ALTER TABLE byright.engine_revisions ADD CHECK (run_id <> 'inject_failure')",
        )
        await assert.rejects(
          store.append(
            {
              ...write,
              hostRunId: "host_failure",
              runId: "inject_failure",
              idempotencyKey: "idem_failure",
            },
            screen,
          ),
          sqlState("23514"),
        )
        assert.equal(
          (
            await admin.query(
              "SELECT count(*)::int AS n FROM byright.engine_runs WHERE run_id='inject_failure'",
            )
          ).rows[0].n,
          0,
        )
      })
      await t.test(
        "restricted login sees no rows without scope, cannot cross scope or mutate records",
        () => verifyScopePolicies({ app, admin }, { scope, other, wrongWorkspace, screen }),
      )
      await t.test("reads and rehashes both stored payloads after database restart", async () => {
        await admin.end()
        await app.end()
        const after = await restart()
        admin = new Pool({ ...after, ...options })
        app = new Pool({ ...after, ...options, user: "screen_test", password })
        store = new CandidateScreenStore(app)
        assert.deepEqual((await store.read(scope, 1)).screen, screen)
        assert.deepEqual((await store.read(scope, 2)).screen, blocked)
        assert.deepEqual((await store.read(other, 1)).screen, blocked)
        // Owner-only fault injection in the disposable cluster: prove the payload, not just the
        // stored hash, is checked. Runtime login has neither table ownership nor UPDATE.
        await admin.query("ALTER TABLE byright.engine_revisions DISABLE TRIGGER USER")
        await admin.query(
          "UPDATE byright.engine_revisions SET screen=$1::jsonb WHERE tenant_id=$2 AND revision=1",
          [JSON.stringify(blocked), scope.tenantId],
        )
        await assert.rejects(store.read(scope, 1), { code: "integrity-failed" })
        await assert.rejects(store.append(write, screen), { code: "integrity-failed" })
        await admin.query(
          "UPDATE byright.engine_revisions SET screen=$1::jsonb WHERE tenant_id=$2 AND workspace_id=$3 AND revision=2",
          [JSON.stringify(screen), scope.tenantId, scope.workspaceId],
        )
        await assert.rejects(
          store.append(
            { ...second, expectedRevision: 2, idempotencyKey: "after_corruption" },
            blocked,
          ),
          { code: "integrity-failed" },
        )
      })
    } finally {
      if (!app.ended) await app.end()
      if (!admin.ended) await admin.end()
    }
  })
})
