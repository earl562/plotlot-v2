import assert from "node:assert/strict"
import { spawnSync } from "node:child_process"
import { randomBytes } from "node:crypto"
import { fileURLToPath } from "node:url"
import { test } from "node:test"
import { Pool } from "pg"
import { CandidateScreenStore } from "@byright/data/candidate-screen-store"
import { command as example } from "../../workflows/tests/synthetic-opportunity.ts"
import { withOwnedPostgres } from "./owned-postgres.mjs"
import { verifySyntheticParcelScreens } from "./synthetic-parcel-screen.mjs"
import { upgradePopulatedV1 } from "./upgrade-parcel-attempt.mjs"

const entry = fileURLToPath(new URL("../../workflows/dist/local-runner.js", import.meta.url))
const scope = {
  tenantId: "tenant_test",
  workspaceId: "workspace_test",
  analysisId: "analysis_test",
  runId: "engine_test",
}
const version = "ByRightLocalInvocationV1"
const append = {
  ...scope,
  hostRunId: example.host.host_run_id,
  actorId: example.actor.actor_id,
  idempotencyKey: example.host.idempotency_key,
  expectedRevision: 0,
}
const read = { version, op: "read", scope, revision: 1 }
function invoke(request, config) {
  const dsn = new URL("postgres://127.0.0.1")
  dsn.port = String(config.port)
  dsn.pathname = "/" + config.database
  dsn.username = config.user
  dsn.password = config.password
  const out = spawnSync(process.execPath, [entry], {
    encoding: "utf8",
    timeout: 15000,
    input: JSON.stringify(request),
    env: { BYRIGHT_ENGINE_DATABASE_URL: dsn.href },
  })
  assert.equal(out.status, 0)
  assert.equal(out.stderr, "")
  return JSON.parse(out.stdout)
}
test("built local runner persists screened blocker and redacted provenance across database and process restart", async (t) => {
  await withOwnedPostgres(async (config, restart) => {
    const password = randomBytes(32).toString("hex")
    const app = (c) => ({ ...c, user: "r8_app", password })
    const admin = new Pool(config)
    let legacy
    try {
      legacy = await upgradePopulatedV1(admin)
      await admin.query(
        `CREATE ROLE r8_app LOGIN NOSUPERUSER NOBYPASSRLS PASSWORD '${password}' IN ROLE byright_engine`,
      )
    } finally {
      await admin.end()
    }
    const command = {
      ...example,
      requested_fact_families: ["property-identity"],
      host: {
        ...example.host,
        submitted_at: new Date().toISOString(),
        deadline_at: new Date(Date.now() + 120000).toISOString(),
      },
    }
    const execute = { version, op: "execute", append, command }
    assert.deepEqual(invoke({ ...execute, append: { ...append, actorId: "wrong" } }, app(config)), {
      ok: false,
      code: "invalid-input",
    })
    assert.deepEqual(invoke(read, app(config)), { ok: false, code: "not-found" })
    assert.deepEqual(
      invoke(
        {
          ...read,
          scope: {
            tenantId: "legacy",
            workspaceId: "legacy",
            analysisId: "legacy",
            runId: "legacy",
          },
        },
        app(config),
      ),
      legacy,
    )
    assert.deepEqual(invoke(execute, config), { ok: false, code: "unsafe-role" })
    const first = invoke(execute, app(config))
    assert.equal(first.ok, true)
    assert.equal(first.screen.code, "identity-unavailable")
    assert.equal(first.screen.pricingStatus, "unpriced")
    assert.equal(first.screen.releaseStatus, "blocked")
    assert.equal(first.screen.verifiedCompCount, 0)
    assert.deepEqual(first.screen.candidateCounts, { land: 0, "finished-sale": 0 })
    const initialApp = new Pool(app(config))
    try {
      t.diagnostic(
        JSON.stringify(
          await verifySyntheticParcelScreens(execute, new CandidateScreenStore(initialApp)),
        ),
      )
    } finally {
      await initialApp.end()
    }
    const fresh = await restart()
    assert.deepEqual(invoke(read, app(fresh)), first)
    const other = { ...scope, workspaceId: "workspace_other" }
    assert.deepEqual(invoke({ ...read, scope: other }, app(fresh)), {
      ok: false,
      code: "not-found",
    })
    const login = new Pool(app(fresh))
    const store = new CandidateScreenStore(login)
    try {
      const attempt = await store.readParcelAttempt(scope, 1)
      assert.equal(attempt.mode, "disabled")
      assert.equal(attempt.outcome, "not-attempted")
      assert.equal(attempt.contentSha256, null)
      assert.match(attempt.capturedAt, /Z$/)
      assert.equal(await store.readParcelAttempt(other, 1), null)
      const matched = await store.readParcelAttempt({ ...scope, runId: "engine_match" }, 1)
      assert.equal(matched.outcome, "observed")
      assert.equal(matched.mode, "synthetic")
      assert.match(matched.contentSha256, /^[a-f0-9]{64}$/)
      t.diagnostic(
        JSON.stringify({
          afterRestart: {
            revision: first.revision,
            hash: first.payloadSha256,
            blocker: first.screen.code,
            pricing: first.screen.pricingStatus,
            release: first.screen.releaseStatus,
            attempt,
            syntheticMatch: matched,
          },
          historicalRevision: legacy.revision,
        }),
      )
      await assert.rejects(
        store.append(append, first.screen, {
          ...attempt,
          capturedAt: new Date(Date.parse(attempt.capturedAt) + 1).toISOString(),
        }),
        { code: "idempotency-conflict" },
      )
      assert.deepEqual(await store.append(append, first.screen, attempt), {
        revision: 1,
        payloadSha256: first.payloadSha256,
      })
      await store.append(
        { ...append, expectedRevision: 1, idempotencyKey: "another" },
        first.screen,
        attempt,
      )
    } finally {
      await login.end()
    }
    const elevated = new Pool(fresh)
    try {
      await elevated.query("ALTER TABLE byright.engine_revisions DISABLE TRIGGER immutable")
      await assert.rejects(
        elevated.query(
          "UPDATE byright.engine_revisions SET parcel_attempt=NULL,attempt_sha256=NULL WHERE run_id=$1",
          [scope.runId],
        ),
        { code: "23514" },
      )
      await elevated.query(
        "UPDATE byright.engine_revisions target SET attempt_sha256=source.attempt_sha256 FROM byright.engine_revisions source WHERE target.run_id=$1 AND source.run_id=$1 AND target.revision=1 AND source.revision=2",
        [scope.runId],
      )
      assert.deepEqual(invoke(read, app(fresh)), { ok: false, code: "integrity-failed" })
    } finally {
      await elevated.end()
    }
  })
})
