import {
  type IssuedSupportRegistry,
  verifyIssuedSupportReceipt,
} from "./issued-support-registry.js"
import {
  type OpportunityDecisionInput,
  OpportunityDecisionInputSchema,
  type OpportunityDecisionProjection,
  OpportunityDecisionProjectionSchema,
} from "./opportunity-contract-models.js"
import {
  buildInitialSupportLedger,
  MUNICIPALITY_LANES,
  WORKFLOW_FACT_FAMILIES,
} from "./support-ledger.js"

export {
  type OpportunityDecisionInput,
  OpportunityDecisionInputSchema,
  type OpportunityDecisionProjection,
  OpportunityDecisionProjectionSchema,
} from "./opportunity-contract-models.js"

export function parseOpportunityDecisionInput(value: unknown): OpportunityDecisionInput {
  return OpportunityDecisionInputSchema.parse(value)
}

export function parseOpportunityDecisionProjection(value: unknown): OpportunityDecisionProjection {
  return OpportunityDecisionProjectionSchema.parse(value)
}

export function evaluateOpportunityDecision(
  input: OpportunityDecisionInput,
  context: {
    receiptRegistry: IssuedSupportRegistry
    evaluatedAt: Date
  },
): OpportunityDecisionProjection {
  const statuses = [
    ["property-identity", input.facts.propertyIdentity.status],
    ["local-truth", input.facts.localTruth.status],
    ["constraints-capacity", input.facts.constraintsCapacity.status],
    ["market-evidence", input.facts.marketEvidence.status],
    ["underwriting", input.facts.underwriting.status],
  ] as const
  const blockers = statuses
    .filter(([, status]) => ["ambiguous", "stale", "conflict"].includes(status))
    .map(([name, status]) => `${name}-${status}`)
  const supportFailures = input.support.coordinateReceipts.map((receipt) =>
    verifyIssuedSupportReceipt(
      context.receiptRegistry,
      {
        receiptId: receipt.evidenceReceiptId,
        county: input.support.county,
        municipalityLane: input.support.municipalityLane,
        workflow: receipt.workflow,
        factFamily: receipt.factFamily,
      },
      context.evaluatedAt,
    ),
  )
  const supportBlockers = [
    ...new Set(
      supportFailures
        .filter((failure) => failure !== undefined)
        .map((failure) =>
          failure === "registry-unverified"
            ? "support-registry-unverified"
            : `support-receipt-${failure}`,
        ),
    ),
  ]
  const supportReceiptCount = supportFailures.filter((failure) => failure === undefined).length
  const requiredSupportCount = WORKFLOW_FACT_FAMILIES.reduce(
    (count, definition) => count + definition.factFamilies.length,
    0,
  )
  const countyDisabled = input.opportunity.county !== "miami-dade"
  const coverageBlockers = countyDisabled
    ? ["county-disabled"]
    : input.support.coordinateReceipts.length === 0
      ? ["outside-coverage"]
      : []
  const blockerCodes = [...blockers, ...coverageBlockers, ...supportBlockers]
  const evidenceReceiptIds = [
    ...input.facts.propertyIdentity.evidenceReceiptIds,
    ...input.facts.localTruth.evidenceReceiptIds,
    ...input.facts.constraintsCapacity.evidenceReceiptIds,
    ...input.facts.marketEvidence.evidenceReceiptIds,
    ...input.facts.underwriting.evidenceReceiptIds,
    ...input.support.coordinateReceipts
      .filter((_, index) => supportFailures[index] === undefined)
      .map((receipt) => receipt.evidenceReceiptId),
  ]
  const isThin = input.facts.marketEvidence.status === "thin"
  const needsReview = input.review.status !== "approved"
  const supportIsPartial = supportReceiptCount > 0 && supportReceiptCount < requiredSupportCount
  const isProvisional = isThin || needsReview || supportIsPartial
  const review = needsReview ? "review-required" : "approved"

  if (blockerCodes.length > 0) {
    return OpportunityDecisionProjectionSchema.parse({
      schemaVersion: "OpportunityDecisionProjectionV1",
      processing: "blocked",
      readiness: "blocked",
      pricing: "unpriced",
      review,
      release: "blocked",
      status: "blocked",
      recommendation: "abstain",
      verifiedCeilingCents: null,
      evidenceReceiptIds,
      blockerCodes,
    })
  }
  if (isProvisional) {
    return OpportunityDecisionProjectionSchema.parse({
      schemaVersion: "OpportunityDecisionProjectionV1",
      processing: "complete",
      readiness: "provisional",
      pricing: "unpriced",
      review,
      release: "blocked",
      status: "provisional",
      recommendation: "abstain",
      verifiedCeilingCents: null,
      evidenceReceiptIds,
      blockerCodes: [
        ...(isThin ? ["thin-comps"] : []),
        ...(needsReview ? ["review-required"] : []),
        ...(supportIsPartial ? ["support-incomplete"] : []),
      ],
    })
  }
  const release = input.requestedRelease ? "released" : "eligible"
  const status = input.requestedRelease ? "released" : "provisional"
  return OpportunityDecisionProjectionSchema.parse({
    schemaVersion: "OpportunityDecisionProjectionV1",
    processing: "complete",
    readiness: "ready",
    pricing: "evidence-supported",
    review: "approved",
    release,
    status,
    recommendation: input.persona.decisionIntent,
    verifiedCeilingCents: input.proposedCeilingCents,
    evidenceReceiptIds,
    blockerCodes: [],
  })
}

export function productContractProjection() {
  return {
    schemaVersion: "PlotLotAcquisitionDecisionContractV1",
    primaryBuyerPersona: {
      buyerKinds: ["general-contractor-developer", "private-investor", "land-developer"],
      roles: ["acquisition-lead", "preconstruction-lead"],
    },
    decisionQuestion: "pursue-or-control-at-verified-ceiling",
    requiredInputs: [
      "persona",
      "opportunity",
      "verified-property-identity",
      "verified-local-truth",
      "verified-constraints-capacity",
      "verified-market-evidence",
      "verified-underwriting",
      "municipality-support-receipts",
      "distinct-reviewer",
    ],
    requiredOutputs: [
      "recommendation",
      "verified-ceiling-cents",
      "readiness-dimensions",
      "blocker-codes",
      "evidence-receipts",
    ],
    dimensions: {
      processing: ["not-started", "running", "complete", "blocked"],
      readiness: ["blocked", "provisional", "ready"],
      pricing: ["unpriced", "provisional", "evidence-supported"],
      review: ["unreviewed", "review-required", "approved"],
      release: ["blocked", "eligible", "released"],
    },
    aggregateStates: ["blocked", "provisional", "released"],
    externalActionBoundary: {
      disabled: [
        "seller-contact",
        "lender-delivery",
        "offer-submission",
        "contract-language",
        "fund-movement",
      ],
      automatic: ["signed-released-status-webhook"],
    },
    privateBetaPolicy: {
      label: "Miami-Dade private beta",
      initialCounty: "miami-dade",
      disabledCounties: ["broward", "palm-beach"],
      countyBooleanImpliesCoverage: false,
    },
    municipalityLanes: MUNICIPALITY_LANES,
    workflowFactFamilies: WORKFLOW_FACT_FAMILIES,
    initialSupportLedger: buildInitialSupportLedger(),
  } as const
}

function canonicalize(value: unknown): unknown {
  if (Array.isArray(value)) {
    return value.map(canonicalize)
  }
  if (value !== null && typeof value === "object") {
    return Object.fromEntries(
      Object.entries(value)
        .sort(([left], [right]) => left.localeCompare(right))
        .map(([key, nested]) => [key, canonicalize(nested)]),
    )
  }
  return value
}

export async function productContractProjectionHash(): Promise<string> {
  const canonical = JSON.stringify(canonicalize(productContractProjection()))
  const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(canonical))
  return Array.from(new Uint8Array(digest), (byte) => byte.toString(16).padStart(2, "0")).join("")
}
