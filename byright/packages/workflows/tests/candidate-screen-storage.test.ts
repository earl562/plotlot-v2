import { expect, it } from "vitest"
import { candidateScreenV1 } from "@byright/domain"
import { analyzeDevelopmentOpportunity } from "@byright/workflows"
import { recordCandidateScreen } from "@byright/workflows/record-candidate-screen"
import { command, given } from "./synthetic-opportunity.js"

it("accepts a real R5 result but rejects private fields and released outcomes", async () => {
  const screen = await analyzeDevelopmentOpportunity(command, given().ports)
  expect(screen.code).toBe("candidate-review-required")
  expect(candidateScreenV1.parse(screen)).toEqual(screen)
  for (const changed of [
    { ...screen, address: "PRIVATE" },
    { ...screen, salesAttempts: [{ ...screen.salesAttempts[0], raw: "PRIVATE" }] },
    { ...screen, code: "PRIVATE" },
    { ...screen, releaseStatus: "released" },
    { ...screen, code: "identity-conflict" },
    { ...screen, trace: ["identity", "identity"] },
    { ...screen, stages: { ...screen.stages, identity: "blocked" } },
    { ...screen, salesAttempts: [...screen.salesAttempts].reverse() },
    { ...screen, candidateCounts: { land: 0, "finished-sale": 2 } },
    { ...screen, candidateCounts: { land: 15, "finished-sale": 1 } },
  ])
    expect(candidateScreenV1.safeParse(changed).success).toBe(false)
})

it("rejects mismatched server scope before observing or writing a candidate screen", async () => {
  const { ports, calls } = given()
  const operation = {
    tenantId: command.host.tenant_id,
    workspaceId: command.host.workspace_id,
    analysisId: command.host.host_analysis_id,
    hostRunId: command.host.host_run_id,
    actorId: command.actor.actor_id,
    runId: "engine_test",
    idempotencyKey: command.host.idempotency_key,
    expectedRevision: 0,
  }
  const store = {
    async append(): Promise<never> {
      throw new Error("unexpected write")
    },
  }
  for (const field of [
    "tenantId",
    "workspaceId",
    "analysisId",
    "hostRunId",
    "actorId",
    "idempotencyKey",
  ]) {
    await expect(
      recordCandidateScreen(
        { command, operation: { ...operation, [field]: "different" } },
        ports,
        store,
      ),
    ).rejects.toMatchObject({ code: "invalid-input" })
  }
  expect(calls).toEqual([])
})
