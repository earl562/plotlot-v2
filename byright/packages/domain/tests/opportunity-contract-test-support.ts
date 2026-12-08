const WORKFLOW_FACTS = {
  "opportunity-intake": ["property-identity", "jurisdiction"],
  "constraints-and-capacity": ["zoning", "development-constraints", "legal-capacity"],
  "market-underwriting": ["land-comps", "finished-resale-comps", "underwriting"],
  "decision-release": ["pricing-readiness", "reviewer-approval"],
} as const

const EVIDENCE_HASHES = [
  "e7be3bd5eb145b048dca59fe07b4e99c661902034d3e8e82632da104b1144aa7",
  "52f0dfae6d116c33b5eb088c288a9096f4d69e48ae001bb623f9d84e8836747a",
  "6cfdf2f11633e5dcec4bc95860e4497d19e5a589e4268a675754dd40a6933f15",
  "c853c5d2013235c49265e156624e97464b4fa75554719931cb3bd760f88cb655",
  "6ca52e77a5fd4ef3c608b1f14570ddb3af6c07f7754410156abfe72a87723ea3",
  "9ee96fb33fe3e5fd225eef95492cfb02327170c54db7c5e2d106ca9039466488",
  "5b1e9ff9adef839ca85936ba3bcb3dd7e7142bcf5cdd71571a9b3e58e88eb711",
  "7712391dbb4c91f55f5e79194bfe3627eefc69d7acfcee58b73d0cf029b0596b",
  "4afe051071b1fd1bb705677859f98a33b19dacc6154372368cc2064d9c236d0e",
  "51544fa4e8cceb9250b81c5a7a10937f4379893810835fea46879157424b7421",
]

function issuedReceiptId(workflow: string, factFamily: string) {
  return `issued:plotlot-public-test-authority:public-test-v1:miami:${workflow}:${factFamily}`
}

type MutableRegistryPayload = {
  schemaVersion: string
  registryId: string
  auditSha256: string
  receipts: Record<string, string | null>[]
}

export function issuedRegistryPayload(): MutableRegistryPayload {
  let index = 0
  return {
    schemaVersion: "IssuedSupportRegistryV2",
    registryId: "plotlot-public-test-registry-2026-07-25",
    auditSha256: "5e694f5ae479bd2036f23d9dcb4bb233f60da3cfc3662985bb7697b0b2fb0e1c",
    receipts: Object.entries(WORKFLOW_FACTS).flatMap(([workflow, facts]) =>
      facts.map((factFamily) => ({
        schemaVersion: "IssuedSupportReceiptV1",
        receiptId: issuedReceiptId(workflow, factFamily),
        county: "miami-dade",
        municipalityLane: "miami",
        workflow,
        factFamily,
        sourceId: "plotlot-public-test-source",
        evidenceSha256: EVIDENCE_HASHES[index++],
        issuerId: "plotlot-public-test-authority",
        keyVersion: "public-test-v1",
        issuedAt: "2026-07-01T00:00:00Z",
        expiresAt: "2027-07-01T00:00:00Z",
        revokedAt: null,
      })),
    ),
  }
}

export function supportPayload(county = "miami-dade", municipalityLane = "miami", complete = true) {
  const coordinateReceipts = Object.entries(WORKFLOW_FACTS).flatMap(([workflow, facts]) =>
    facts.map((factFamily) => ({
      workflow,
      factFamily,
      evidenceReceiptId:
        county === "miami-dade" && municipalityLane === "miami"
          ? issuedReceiptId(workflow, factFamily)
          : `unissued:${county}:${municipalityLane}:${workflow}:${factFamily}`,
    })),
  )
  return {
    county,
    municipalityLane,
    coordinateReceipts: complete ? coordinateReceipts : [],
  }
}

export function decisionPayload(overrides: Readonly<Record<string, string | boolean>> = {}) {
  const statuses = {
    identity: overrides.identity ?? "verified",
    localTruth: overrides.localTruth ?? "verified",
    capacity: overrides.capacity ?? "verified",
    market: overrides.market ?? "verified",
    underwriting: overrides.underwriting ?? "verified",
    support: overrides.support ?? "supported",
  }
  return {
    schemaVersion: "OpportunityDecisionInputV1",
    persona: {
      buyerKind: "general-contractor-developer",
      role: "acquisition-lead",
      decisionIntent: "control",
      targetStrategy: "build-to-sell",
    },
    opportunity: {
      externalId: "golden-001",
      address: "100 Test Ave, Miami, FL 33101",
      county: "miami-dade",
      municipalityLane: "miami",
      developmentProgramId: "program-001",
    },
    facts: {
      propertyIdentity: {
        status: statuses.identity,
        evidenceReceiptIds: ["receipt-identity"],
      },
      localTruth: { status: statuses.localTruth, evidenceReceiptIds: ["receipt-truth"] },
      constraintsCapacity: {
        status: statuses.capacity,
        evidenceReceiptIds: ["receipt-capacity"],
      },
      marketEvidence: { status: statuses.market, evidenceReceiptIds: ["receipt-market"] },
      underwriting: {
        status: statuses.underwriting,
        evidenceReceiptIds: ["receipt-underwriting"],
      },
    },
    support: supportPayload("miami-dade", "miami", statuses.support === "supported"),
    proposedCeilingCents: 52_500_000,
    review: {
      status: "approved",
      analystId: "analyst-001",
      reviewerId: "reviewer-002",
    },
    requestedRelease: overrides.requestedRelease ?? true,
    externalAction: "none",
  }
}
