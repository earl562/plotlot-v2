import { z } from "zod"
import { countyForLane } from "./support-coordinate.js"
import { MUNICIPALITY_LANES, WORKFLOW_FACT_FAMILIES } from "./support-ledger.js"

const RegistryIdSchema = z.enum([
  "plotlot-public-test-registry-2026-07-25",
  "plotlot-public-test-registry-revoked-2026-07-24",
])

const RECEIPT_EVIDENCE = [
  [
    "opportunity-intake",
    "property-identity",
    "e7be3bd5eb145b048dca59fe07b4e99c661902034d3e8e82632da104b1144aa7",
  ],
  [
    "opportunity-intake",
    "jurisdiction",
    "52f0dfae6d116c33b5eb088c288a9096f4d69e48ae001bb623f9d84e8836747a",
  ],
  [
    "constraints-and-capacity",
    "zoning",
    "6cfdf2f11633e5dcec4bc95860e4497d19e5a589e4268a675754dd40a6933f15",
  ],
  [
    "constraints-and-capacity",
    "development-constraints",
    "c853c5d2013235c49265e156624e97464b4fa75554719931cb3bd760f88cb655",
  ],
  [
    "constraints-and-capacity",
    "legal-capacity",
    "6ca52e77a5fd4ef3c608b1f14570ddb3af6c07f7754410156abfe72a87723ea3",
  ],
  [
    "market-underwriting",
    "land-comps",
    "9ee96fb33fe3e5fd225eef95492cfb02327170c54db7c5e2d106ca9039466488",
  ],
  [
    "market-underwriting",
    "finished-resale-comps",
    "5b1e9ff9adef839ca85936ba3bcb3dd7e7142bcf5cdd71571a9b3e58e88eb711",
  ],
  [
    "market-underwriting",
    "underwriting",
    "7712391dbb4c91f55f5e79194bfe3627eefc69d7acfcee58b73d0cf029b0596b",
  ],
  [
    "decision-release",
    "pricing-readiness",
    "4afe051071b1fd1bb705677859f98a33b19dacc6154372368cc2064d9c236d0e",
  ],
  [
    "decision-release",
    "reviewer-approval",
    "51544fa4e8cceb9250b81c5a7a10937f4379893810835fea46879157424b7421",
  ],
] as const

function canonicalize(value: unknown): unknown {
  if (Array.isArray(value)) return value.map(canonicalize)
  if (value !== null && typeof value === "object") {
    return Object.fromEntries(
      Object.entries(value)
        .sort(([left], [right]) => left.localeCompare(right))
        .map(([key, nested]) => [key, canonicalize(nested)]),
    )
  }
  return value
}

function canonicalRegistry(value: {
  schemaVersion: string
  registryId: string
  receipts: readonly unknown[]
}): string {
  return JSON.stringify(
    canonicalize({
      schemaVersion: value.schemaVersion,
      registryId: value.registryId,
      receipts: value.receipts,
    }),
  )
}

export async function issuedSupportRegistryAuditSha256(value: {
  schemaVersion: string
  registryId: string
  receipts: readonly unknown[]
}): Promise<string> {
  const digest = await crypto.subtle.digest(
    "SHA-256",
    new TextEncoder().encode(canonicalRegistry(value)),
  )
  return [...new Uint8Array(digest)].map((byte) => byte.toString(16).padStart(2, "0")).join("")
}

function expectedRegistry(registryId: z.infer<typeof RegistryIdSchema>) {
  const revoked = registryId === "plotlot-public-test-registry-revoked-2026-07-24"
  return {
    schemaVersion: "IssuedSupportRegistryV2",
    registryId,
    receipts: RECEIPT_EVIDENCE.map(([workflow, factFamily, evidenceSha256], index) => ({
      schemaVersion: "IssuedSupportReceiptV1",
      receiptId: `issued:plotlot-public-test-authority:public-test-v1:miami:${workflow}:${factFamily}`,
      county: "miami-dade",
      municipalityLane: "miami",
      workflow,
      factFamily,
      sourceId: "plotlot-public-test-source",
      evidenceSha256,
      issuerId: "plotlot-public-test-authority",
      keyVersion: "public-test-v1",
      issuedAt: "2026-07-01T00:00:00Z",
      expiresAt: "2027-07-01T00:00:00Z",
      revokedAt: revoked && index === 0 ? "2026-07-24T00:00:00Z" : null,
    })),
  }
}

const SUPPORTED_REGISTRIES = new Map(
  [
    [
      "plotlot-public-test-registry-2026-07-25",
      "5e694f5ae479bd2036f23d9dcb4bb233f60da3cfc3662985bb7697b0b2fb0e1c",
    ],
    [
      "plotlot-public-test-registry-revoked-2026-07-24",
      "251c8b36f80a7d2ca792868900a75c8589334914a4257f36c69a392f1f271098",
    ],
  ].map(([registryId, auditSha256]) => [
    registryId,
    {
      auditSha256,
      canonical: canonicalRegistry(
        expectedRegistry(registryId as z.infer<typeof RegistryIdSchema>),
      ),
    },
  ]),
)

const IssuedSupportReceiptSchema = z
  .object({
    schemaVersion: z.literal("IssuedSupportReceiptV1"),
    receiptId: z.string().min(1),
    county: z.enum(["miami-dade", "broward", "palm-beach"]),
    municipalityLane: z.enum(MUNICIPALITY_LANES.map((lane) => lane.municipalityLane)),
    workflow: z.enum(WORKFLOW_FACT_FAMILIES.map((entry) => entry.workflow)),
    factFamily: z.enum(WORKFLOW_FACT_FAMILIES.flatMap((entry) => entry.factFamilies)),
    sourceId: z.string().min(1),
    evidenceSha256: z.string().regex(/^[0-9a-f]{64}$/),
    issuerId: z.literal("plotlot-public-test-authority"),
    keyVersion: z.literal("public-test-v1"),
    issuedAt: z.iso.datetime({ offset: true }),
    expiresAt: z.iso.datetime({ offset: true }),
    revokedAt: z.iso.datetime({ offset: true }).nullable(),
  })
  .strict()
  .superRefine((value, context) => {
    if (countyForLane(value.municipalityLane) !== value.county) {
      context.addIssue({ code: "custom", message: "receipt lane does not belong to county" })
    }
    if (Date.parse(value.issuedAt) >= Date.parse(value.expiresAt)) {
      context.addIssue({ code: "custom", message: "issuedAt must precede expiresAt" })
    }
  })

const IssuedSupportRegistrySchema = z
  .object({
    schemaVersion: z.literal("IssuedSupportRegistryV2"),
    registryId: RegistryIdSchema,
    auditSha256: z.string().regex(/^[0-9a-f]{64}$/),
    receipts: z.array(IssuedSupportReceiptSchema),
  })
  .strict()
  .superRefine((value, context) => {
    const ids = value.receipts.map((receipt) => receipt.receiptId)
    const coordinates = value.receipts.map((receipt) =>
      [receipt.county, receipt.municipalityLane, receipt.workflow, receipt.factFamily].join(":"),
    )
    if (new Set(ids).size !== ids.length) {
      context.addIssue({ code: "custom", message: "issued receipt IDs must be unique" })
    }
    if (new Set(coordinates).size !== coordinates.length) {
      context.addIssue({ code: "custom", message: "issued receipt coordinates must be unique" })
    }
    const expected = SUPPORTED_REGISTRIES.get(value.registryId)
    if (
      expected === undefined ||
      value.auditSha256 !== expected.auditSha256 ||
      canonicalRegistry(value) !== expected.canonical
    ) {
      context.addIssue({
        code: "custom",
        message: "registry content does not match its pinned audit digest",
      })
    }
  })

type ParsedIssuedSupportRegistry = z.infer<typeof IssuedSupportRegistrySchema>
type IssuedSupportReceipt = Readonly<ParsedIssuedSupportRegistry["receipts"][number]>
export type IssuedSupportRegistry = Readonly<{
  schemaVersion: "IssuedSupportRegistryV2"
  registryId: z.infer<typeof RegistryIdSchema>
  auditSha256: string
  receipts: readonly IssuedSupportReceipt[]
}>
export type ReceiptFailure =
  | "unissued"
  | "rebound"
  | "revoked"
  | "expired"
  | "not-yet-issued"
  | "registry-unverified"

const verifiedRegistries = new WeakSet<object>()

export function parseIssuedSupportRegistry(value: unknown): IssuedSupportRegistry {
  const parsed = IssuedSupportRegistrySchema.parse(value)
  const receipts = Object.freeze(parsed.receipts.map((receipt) => Object.freeze({ ...receipt })))
  const registry = Object.freeze({
    schemaVersion: parsed.schemaVersion,
    registryId: parsed.registryId,
    auditSha256: parsed.auditSha256,
    receipts,
  })
  verifiedRegistries.add(registry)
  return registry
}

export function isVerifiedIssuedSupportRegistry(value: unknown): value is IssuedSupportRegistry {
  if (typeof value !== "object" || value === null || !verifiedRegistries.has(value)) return false
  const registry = value as IssuedSupportRegistry
  const expected = SUPPORTED_REGISTRIES.get(registry.registryId)
  return (
    expected !== undefined &&
    registry.auditSha256 === expected.auditSha256 &&
    canonicalRegistry(registry) === expected.canonical
  )
}

export function verifyIssuedSupportReceipt(
  registry: IssuedSupportRegistry,
  coordinate: {
    receiptId: string
    county: string
    municipalityLane: string
    workflow: string
    factFamily: string
  },
  evaluatedAt: Date,
): ReceiptFailure | undefined {
  if (!Number.isFinite(evaluatedAt.getTime())) {
    throw new Error("evaluatedAt must be a valid timestamp")
  }
  if (!isVerifiedIssuedSupportRegistry(registry)) return "registry-unverified"
  const issued = registry.receipts.find((receipt) => receipt.receiptId === coordinate.receiptId)
  if (issued === undefined) return "unissued"
  if (
    issued.county !== coordinate.county ||
    issued.municipalityLane !== coordinate.municipalityLane ||
    issued.workflow !== coordinate.workflow ||
    issued.factFamily !== coordinate.factFamily
  ) {
    return "rebound"
  }
  if (issued.revokedAt !== null && Date.parse(issued.revokedAt) <= evaluatedAt.getTime()) {
    return "revoked"
  }
  if (Date.parse(issued.expiresAt) <= evaluatedAt.getTime()) return "expired"
  if (Date.parse(issued.issuedAt) > evaluatedAt.getTime()) return "not-yet-issued"
  return undefined
}
