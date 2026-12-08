import { assertNever } from "@byright/domain"
import type { SalesAttempt } from "./sales-attempts.js"
import type { PalmBeachPropertySalesHttpClient, PalmBeachSalesSubjectCode } from "@byright/data"

export type OpportunityStageStatus = "not-started" | "completed" | "blocked"
export type OpportunityStage =
  | "identity"
  | "localTruth"
  | "legalCapacity"
  | "developmentPrograms"
  | "marketEvidence"

export type OpportunityStageSummary = {
  readonly identity: OpportunityStageStatus
  readonly localTruth: OpportunityStageStatus
  readonly legalCapacity: OpportunityStageStatus
  readonly developmentPrograms: OpportunityStageStatus
  readonly marketEvidence: OpportunityStageStatus
  readonly underwriting: OpportunityStageStatus
  readonly review: OpportunityStageStatus
}

export function createOpportunityStageSummary(
  stage: OpportunityStage,
  status: Exclude<OpportunityStageStatus, "not-started">,
): OpportunityStageSummary {
  const notStarted = {
    localTruth: "not-started",
    legalCapacity: "not-started",
    developmentPrograms: "not-started",
    marketEvidence: "not-started",
    underwriting: "not-started",
    review: "not-started",
  } as const
  switch (stage) {
    case "identity":
      return { identity: status, ...notStarted }
    case "localTruth":
      return { identity: "completed", ...notStarted, localTruth: status }
    case "legalCapacity":
      return {
        identity: "completed",
        ...notStarted,
        localTruth: "completed",
        legalCapacity: status,
      }
    case "developmentPrograms":
      return {
        identity: "completed",
        ...notStarted,
        localTruth: "completed",
        legalCapacity: "completed",
        developmentPrograms: status,
      }
    case "marketEvidence":
      return {
        identity: "completed",
        ...notStarted,
        localTruth: "completed",
        legalCapacity: "completed",
        developmentPrograms: "completed",
        marketEvidence: status,
      }
    default:
      return assertNever(stage)
  }
}

export type ReviewCode =
  | PalmBeachSalesSubjectCode
  | "command-invalid"
  | "unsupported-scope"
  | "run-window-invalid"
  | "identity-conflict"
  | "identity-unavailable"
  | "identity-ambiguous"
  | "local-truth-unavailable"
  | "legal-capacity-unavailable"
  | "program-ineligible"
  | "sales-unavailable"
  | "candidate-review-required"
  | "requested-scope-complete"

export type StageResolution<T> =
  | { readonly kind: "resolved"; readonly value: T }
  | { readonly kind: "blocked"; readonly code: ReviewCode }

export type ReadKey = {
  readonly tenantId: string
  readonly workspaceId: string
  readonly county: "palm-beach"
  readonly municipality: string
  readonly parcelId: string
  readonly asOf: string
}

export type DevelopmentOpportunityDependencies = {
  readonly asOf: string
  readonly readParcels: (key: ReadKey) => Promise<unknown>
  readonly readZoning: (key: ReadKey) => Promise<unknown>
  readonly readRule: (key: ReadKey, district: string) => Promise<unknown>
  readonly readProgram: (key: ReadKey, programId: string) => Promise<unknown>
  readonly salesTransport: PalmBeachPropertySalesHttpClient
}

export type CandidateCounts = Readonly<Record<"land" | "finished-sale", number>>

export type OpportunityAnalysis = {
  readonly executionScope: "candidate-screen-only"
  readonly legalCapacityStatus: "not-adjudicated"
  readonly trace: readonly OpportunityStage[]
  readonly salesAttempts: readonly SalesAttempt[]
  readonly stages: OpportunityStageSummary
  readonly code: ReviewCode
  readonly candidateCounts: CandidateCounts
  readonly verifiedCompCount: 0
  readonly pricingStatus: "unpriced"
  readonly decision: "review"
  readonly releaseStatus: "blocked"
}
