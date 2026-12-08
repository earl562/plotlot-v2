import assert from "node:assert/strict"
import { runLocalEngine } from "../../workflows/dist/local-engine.js"
import { parseLocalInvocation } from "../../workflows/dist/local-invocation.js"

// Test-only in-process wire transport. No network fixtures, executable path, test flag or
// synthetic provider is selectable in the production process. This cannot prove source accuracy.
export async function verifySyntheticParcelScreens(execute, store) {
  const observed = []
  const pcn = execute.command.opportunity.parcel_id
  const attributes = {
    PARID: pcn,
    PARCEL_NUMBER: pcn,
    SITE_ADDR_STR: "SYNTHETIC SUBJECT",
    MUNICIPALITY: "West Palm Beach",
    ACRES: 1,
  }
  const feature = { attributes }
  for (const [id, county, features, code] of [
    ["match", "palm-beach", [feature], "requested-scope-complete"],
    [
      "wrong",
      "palm-beach",
      [{ attributes: { ...attributes, PARCEL_NUMBER: "8".repeat(17) } }],
      "identity-conflict",
    ],
    ["duplicate", "palm-beach", [feature, feature], "identity-ambiguous"],
    ...["broward", "miami-dade", "mecklenburg", "gaston"].map((county) => [
      county,
      county,
      [feature],
      "unsupported-scope",
    ]),
  ]) {
    const ids = {
      runId: "engine_" + id,
      hostRunId: "hostrun_" + id,
      idempotencyKey: "idem_synthetic_r8_" + id,
    }
    const request = {
      ...execute,
      append: { ...execute.append, ...ids },
      command: {
        ...execute.command,
        opportunity: { ...execute.command.opportunity, county },
        host: {
          ...execute.command.host,
          host_run_id: ids.hostRunId,
          idempotency_key: ids.idempotencyKey,
        },
      },
    }
    const input = parseLocalInvocation(Buffer.from(JSON.stringify(request)))
    const { tenantId, workspaceId, analysisId, runId } = input.append
    const scope = { tenantId, workspaceId, analysisId, runId }
    let attempts = 0
    const transport = {
      mode: "synthetic",
      fetch: async () => {
        attempts++
        return Response.json({ features })
      },
    }
    const result = await runLocalEngine(input, store, transport)
    assert.equal(result.ok, true)
    assert.equal(result.screen.code, code)
    assert.equal(result.screen.pricingStatus, "unpriced")
    assert.equal(result.screen.releaseStatus, "blocked")
    assert.equal(result.screen.verifiedCompCount, 0)
    const audit = await store.readParcelAttempt(scope, 1)
    if (code === "unsupported-scope") {
      assert.equal(audit, null)
      assert.equal(attempts, 0)
    } else {
      assert.equal(attempts, 1)
      assert.equal(audit.mode, "synthetic")
      assert.equal(audit.outcome, code === "requested-scope-complete" ? "observed" : code)
      assert.deepEqual(Object.keys(audit).sort(), [
        "capturedAt",
        "contentSha256",
        "mode",
        "outcome",
        "source",
      ])
      if (audit.outcome === "observed") assert.match(audit.contentSha256, /^[a-f0-9]{64}$/)
      else assert.equal(audit.contentSha256, null)
      await assert.rejects(runLocalEngine(input, store, transport), { code: "stale-revision" })
      assert.equal(attempts, 1)
    }
    observed.push({
      scenario: id,
      code: result.screen.code,
      verifiedComps: result.screen.verifiedCompCount,
      calls: attempts,
      mode: audit?.mode ?? null,
      outcome: audit?.outcome ?? null,
    })
  }
  return observed
}
