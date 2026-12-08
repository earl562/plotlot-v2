import { z } from "zod"

export const id = z.string().regex(/^[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}$/)
export const hash = z.string().regex(/^[0-9a-f]{64}$/)
export const day = z.iso.date()
export const scopeSchema = z
  .strictObject({
    tenantId: id,
    workspaceId: id,
    analysisId: id,
    runId: id,
    parentSha256: hash,
  })
  .readonly()
export type CompScope = z.infer<typeof scopeSchema>
export const reviewClosuresSchema = z
  .strictObject({ subject: hash, land: hash, "finished-sale": hash, yield: hash, costs: hash })
  .readonly()
export type ReviewClosures = z.infer<typeof reviewClosuresSchema>
export const batchReviewSchema = z
  .strictObject({
    scope: scopeSchema,
    packetSha256: hash,
    principalId: id,
    approvalId: id,
    closures: reviewClosuresSchema,
  })
  .readonly()
export const economicBasisKeys = [
  "hard",
  "soft",
  "site",
  "permits",
  "contingency",
  "selling",
  "carry",
  "financing",
  "profit",
  "financingCeiling",
] as const
const citationPurpose = z.enum([
  "identity",
  "jurisdiction",
  "yield",
  "market-policy",
  "enumeration",
  "retrieval-page",
  "recording",
  "sale-qualification",
  "sale-product",
  "row-deed-crosswalk",
  ...economicBasisKeys,
])
export const citationQuerySchema = z
  .strictObject({
    sha256: hash,
    recordSha256: hash,
    purpose: citationPurpose,
    effectiveOn: day,
    asOf: day,
  })
  .readonly()
export type CitationQuery = z.infer<typeof citationQuerySchema>
export const citationReceiptSchema = z
  .strictObject({
    ...citationQuerySchema.unwrap().shape,
    scope: scopeSchema,
    rightsRef: hash,
    provenanceRoot: hash,
  })
  .readonly()

// This interface is provided by an authenticated host, never deserialized from caller JSON.
// load: only rights/current-grant checked, immutable, normalized records with the requested digest.
// review: only a current, qualified human's persisted review of this exact, exhaustive packet.
export interface CompAuthority {
  load(scope: CompScope, sha256: string): Promise<unknown>
  // Only stored, independently verified extraction/rights receipts for this exact record and fact.
  cite(scope: CompScope, query: CitationQuery): Promise<unknown>
  review(scope: CompScope, packetSha256: string): Promise<unknown>
}

export async function resolveCitation(
  authority: CompAuthority,
  scope: CompScope,
  query: CitationQuery,
) {
  const raw = await Promise.resolve()
    .then(() => authority.cite(scope, query))
    .catch(() => null)
  const receipt = citationReceiptSchema.safeParse(raw)
  if (!receipt.success) return null
  const { scope: bound, rightsRef, provenanceRoot, ...returned } = receipt.data
  if (
    (await decisionDigest(bound)) !== (await decisionDigest(scope)) ||
    (await decisionDigest(returned)) !== (await decisionDigest(query))
  )
    return null
  return { rightsRef, provenanceRoot } as const
}

// Only parsed JSON records are digested. Keys sorted by JS UTF-16 code units; no locale/defaults.
function canonicalText(value: unknown): string {
  if (
    value === null ||
    typeof value === "string" ||
    typeof value === "boolean" ||
    (typeof value === "number" && Number.isSafeInteger(value))
  )
    return JSON.stringify(value)
  if (Array.isArray(value)) return "[" + value.map(canonicalText).join(",") + "]"
  if (typeof value !== "object") throw new TypeError("Not canonical decision JSON")
  return (
    "{" +
    Object.entries(value)
      .sort(([a], [b]) => (a < b ? -1 : a > b ? 1 : 0))
      .map(([k, v]) => JSON.stringify(k) + ":" + canonicalText(v))
      .join(",") +
    "}"
  )
}
export async function decisionDigest(value: unknown): Promise<string> {
  const bytes = new TextEncoder().encode(canonicalText(value))
  return Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256", bytes)), (x) =>
    x.toString(16).padStart(2, "0"),
  ).join("")
}
