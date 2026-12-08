import { assertProtocolComponent, ProtocolValidationError } from "@byright/contracts"
import type { OpportunityCommandV1 } from "@byright/contracts"
import openApiDocument from "@byright/contracts/openapi.json" with { type: "json" }
import { canonicalPalmBeachPcn } from "@byright/data"
import { z } from "zod"
import type { SalesAttempt } from "./sales-attempts.js"
import { resolveMarketEvidence } from "./development-opportunity-market-evidence.js"
import {
  reconcileIdentity,
  resolveLocalTruth,
  deriveLegalCapacity,
  validateDevelopmentPrograms,
} from "./development-opportunity-observations.js"
import {
  createOpportunityStageSummary,
  type CandidateCounts,
  type DevelopmentOpportunityDependencies,
  type OpportunityAnalysis,
  type OpportunityStage,
  type ReadKey,
  type ReviewCode,
} from "./development-opportunity-stages.js"

export type {
  DevelopmentOpportunityDependencies,
  OpportunityAnalysis,
} from "./development-opportunity-stages.js"

const clock = z.iso.datetime({ offset: true })

function isCommand(input: unknown): input is OpportunityCommandV1 {
  try {
    assertProtocolComponent(openApiDocument, "OpportunityCommandV1", input)
    return true
  } catch (error) {
    if (error instanceof ProtocolValidationError) return false
    throw error
  }
}

// Observation readers may fail synchronously or asynchronously. Never export provider details.
async function readObservation(read: () => Promise<unknown>): Promise<unknown> {
  try {
    return await read()
  } catch {
    return null
  }
}

// Internal executor. The caller owns authorization, the run clock, tenant-scoped observation
// readers and bounded transport. There is no public transport, persistence or release operation.
export async function analyzeDevelopmentOpportunity(
  command: unknown,
  dependencies: DevelopmentOpportunityDependencies,
): Promise<OpportunityAnalysis> {
  const trace: OpportunityStage[] = []
  const finish = (
    code: ReviewCode,
    counts: CandidateCounts = { land: 0, "finished-sale": 0 },
    salesAttempts: readonly SalesAttempt[] = [],
  ): OpportunityAnalysis => {
    const stage = trace.at(-1)
    const completed = code === "candidate-review-required" || code === "requested-scope-complete"
    const stages =
      stage === undefined
        ? {
            ...createOpportunityStageSummary("identity", "blocked"),
            identity: "not-started" as const,
          }
        : createOpportunityStageSummary(stage, completed ? "completed" : "blocked")
    return {
      executionScope: "candidate-screen-only",
      legalCapacityStatus: "not-adjudicated",
      trace,
      stages,
      code,
      candidateCounts: counts,
      salesAttempts,
      verifiedCompCount: 0,
      pricingStatus: "unpriced",
      decision: "review",
      releaseStatus: "blocked",
    }
  }

  if (!isCommand(command)) return finish("command-invalid")
  const asOf = dependencies.asOf
  if (
    !clock.safeParse(asOf).success ||
    Date.parse(asOf) < Date.parse(command.host.submitted_at) ||
    Date.parse(asOf) >= Date.parse(command.host.deadline_at)
  )
    return finish("run-window-invalid")
  const { address, parcel_id, county, municipality, development_program_id } = command.opportunity
  const requested = new Set(command.requested_fact_families)
  if (
    county !== "palm-beach" ||
    !requested.has("property-identity") ||
    (requested.has("constraints-capacity") && !requested.has("local-truth")) ||
    (requested.has("market-evidence") && !requested.has("constraints-capacity")) ||
    ((requested.has("underwriting") || requested.has("opportunity-analysis")) &&
      !requested.has("market-evidence")) ||
    command.host.tenant_id !== command.actor.tenant_id
  )
    return finish("unsupported-scope")
  const programRequest = {
    id: development_program_id,
    strategy: command.acquisition_profile.strategy,
  }
  trace.push("identity")
  const parcelId = canonicalPalmBeachPcn(parcel_id)
  if (parcelId === undefined) return finish("identity-unavailable")
  const key: ReadKey = Object.freeze({
    asOf,
    county,
    municipality,
    parcelId,
    tenantId: command.host.tenant_id,
    workspaceId: command.host.workspace_id,
  })
  const identity = reconcileIdentity(
    key,
    address,
    await readObservation(() => dependencies.readParcels(key)),
  )
  if (identity.kind === "blocked") return finish(identity.code)

  if (!requested.has("local-truth")) return finish("requested-scope-complete")
  trace.push("localTruth")
  const localTruth = resolveLocalTruth(
    key,
    await readObservation(() => dependencies.readZoning(key)),
  )
  if (localTruth.kind === "blocked") return finish(localTruth.code)

  if (!requested.has("constraints-capacity")) return finish("requested-scope-complete")
  trace.push("legalCapacity")
  const legalCapacity = deriveLegalCapacity(
    { key, parcel: identity.value, zoning: localTruth.value },
    await readObservation(() => dependencies.readRule(key, localTruth.value.district)),
  )
  if (legalCapacity.kind === "blocked") return finish(legalCapacity.code)

  if (!requested.has("market-evidence")) return finish("requested-scope-complete")
  trace.push("developmentPrograms")
  const proposed = validateDevelopmentPrograms(
    programRequest,
    legalCapacity.value,
    await readObservation(() => dependencies.readProgram(key, programRequest.id)),
  )
  if (proposed.kind === "blocked") return finish(proposed.code)

  trace.push("marketEvidence")
  const marketEvidence = await resolveMarketEvidence(
    key,
    identity.value.address,
    dependencies.salesTransport,
  )
  return finish(marketEvidence.code, marketEvidence.counts, marketEvidence.attempts)
}
