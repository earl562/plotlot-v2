import { z } from "zod"

import { id, hash, day, scopeSchema } from "./comp-authority.js"
export {
  decisionDigest,
  resolveCitation,
  batchReviewSchema,
  reviewClosuresSchema,
  economicBasisKeys,
  citationQuerySchema,
  citationReceiptSchema,
  type CompScope,
  type CompAuthority,
  type CitationQuery,
  type ReviewClosures,
} from "./comp-authority.js"
const pcn = z.string().regex(/^\d{17}$/)
const maximumRows = 256
const count = z.int().min(0).max(maximumRows)
const sqft = z.int().min(0).max(1_000_000)
const cents = z.int().min(0).max(1_000_000_000_000)
const dates = { effectiveFrom: day, expiresOn: day }
export const compLanes = ["land", "finished-sale"] as const
export type CompLane = (typeof compLanes)[number]
const selection = z
  .discriminatedUnion("decision", [
    z.strictObject({
      decision: z.literal("include"),
      reason: z.literal("comparable"),
      transactionRef: hash,
      productRef: hash,
      crosswalkRef: hash,
    }),
    z.strictObject({
      decision: z.literal("exclude"),
      reason: z.enum([
        "duplicate",
        "subject",
        "wrong-product",
        "unqualified",
        "insufficient-evidence",
        "outside-policy",
      ]),
      transactionRef: hash.nullable(),
      productRef: hash.nullable(),
      crosswalkRef: hash.nullable(),
    }),
  ])
  .readonly()
const selections = z
  .strictObject({ retrievalRef: hash, selections: z.array(selection).max(maximumRows).readonly() })
  .readonly()
export const compPacketSchema = z
  .strictObject({
    version: z.literal("single-home-comp-packet.v1"),
    scope: scopeSchema,
    asOf: day,
    subjectParcelId: pcn,
    programRef: hash,
    marketPolicyRef: hash,
    costProfileRef: hash.nullable(),
    lanes: z.strictObject({ land: selections, "finished-sale": selections }).readonly(),
  })
  .readonly()
export type CompPacket = z.infer<typeof compPacketSchema>
export const compProgramSchema = z
  .strictObject({
    kind: z.literal("program.v1"),
    subjectParcelId: pcn,
    county: z.literal("palm-beach"),
    jurisdiction: id,
    marketArea: id,
    strategy: z.literal("build-to-sell"),
    product: z.literal("single-family"),
    units: z.int().positive().max(100),
    lotSqft: sqft.min(1),
    finishedSqft: sqft.min(1),
    ...dates,
    legalBasis: z.enum(["by-right", "discretionary", "unresolved"]),
    identityRef: hash,
    jurisdictionRef: hash,
    yieldRef: hash,
    controllingConstraint: id,
  })
  .readonly()
export const compPolicySchema = z
  .strictObject({
    kind: z.literal("market-policy.v1"),
    ...dates,
    minimumPerLane: count.min(2),
    lookbackDays: z.int().positive().max(3650),
    areaToleranceBps: z.int().min(0).max(10000),
    policyBasis: hash,
  })
  .readonly()
const rowSchema = z
  .strictObject({
    status: z.enum(["candidate", "current-use-mismatch", "subject", "malformed"]),
    parcelId: pcn.nullable(),
    saleDate: day.nullable(),
    priceCents: cents.min(1).nullable(),
  })
  .readonly()
const search = {
  lane: z.enum(compLanes),
  subjectParcelId: pcn,
  asOf: day,
  marketPolicyRef: hash,
  marketArea: id,
}
// Independently sealed catalog/query-count receipt, not a denominator inferred from the observed array.
export const enumerationSchema = z
  .strictObject({
    kind: z.literal("enumeration.v1"),
    ...search,
    totalRows: count,
    orderedPages: z.array(hash).min(1).max(8).readonly(),
    sourceIndexRef: hash,
  })
  .readonly()
export const retrievalSchema = z
  .strictObject({
    kind: z.literal("retrieval.v1"),
    ...search,
    enumerationRef: hash,
    expectedRows: count,
    pages: z
      .array(
        z
          .strictObject({
            sourceRef: hash,
            continuation: z.enum(["more", "terminal", "unknown"]),
            rows: z.array(rowSchema).max(maximumRows).readonly(),
          })
          .readonly(),
      )
      .min(1)
      .max(8)
      .readonly(),
  })
  .readonly()
export const deedSchema = z
  .strictObject({
    kind: z.literal("deed.v1"),
    county: z.literal("palm-beach"),
    eventId: id,
    book: z.int().positive().max(99999999),
    page: z.int().positive().max(99999999),
    parcelIds: z.array(pcn).min(1).max(64).readonly(),
    saleDate: day,
    considerationCents: cents.min(1),
    qualification: z.enum(["qualified-arm-length", "excluded", "unknown"]),
    recordingRef: hash,
    qualificationRef: hash,
  })
  .readonly()
export const rowDeedCrosswalkSchema = z
  .strictObject({
    kind: z.literal("row-deed-crosswalk.v1"),
    retrievalRef: hash,
    sourcePageRef: hash,
    pageRow: count,
    transactionRef: hash,
    resolution: z.enum(["unique-recording-reference", "ambiguous", "unavailable"]),
    linkSourceRef: hash,
  })
  .readonly()
export const saleProductSchema = z
  .strictObject({
    kind: z.literal("at-sale-product.v1"),
    eventId: id,
    parcelId: pcn,
    asOfSale: day,
    jurisdiction: id,
    marketArea: id,
    use: z.enum(["vacant-land", "completed-single-family", "multifamily", "other", "unknown"]),
    units: z.int().min(0).max(1000),
    lotSqft: sqft.min(1),
    finishedSqft: sqft,
    productSourceRef: hash,
  })
  .readonly()
const cost = z.strictObject({ cents, basisRef: hash }).readonly()
export const fixedCostsSchema = z
  .strictObject({
    kind: z.literal("fixed-one-home-costs.v1"),
    programRef: hash,
    ...dates,
    currency: z.literal("USD"),
    termMonths: z.int().positive().max(120),
    financeBasis: z.literal("fixed-charges-for-term"),
    profitBasis: z.literal("fixed-dollar"),
    hard: cost,
    soft: cost,
    site: cost,
    permits: cost,
    contingency: cost,
    selling: cost,
    carry: cost,
    financing: cost,
    profit: cost,
    financingCeiling: cost,
  })
  .readonly()
export type ProgramFacts = z.infer<typeof compProgramSchema>
export type MarketPolicy = z.infer<typeof compPolicySchema>
export type FixedCosts = z.infer<typeof fixedCostsSchema>
export type SaleEvent = Readonly<{
  eventId: string
  parcelId: string
  saleDate: string
  priceCents: number
  areaSqft: number
  transactionRef: string
  productRef: string
  sourcePageRef: string
  pageRow: number
}>

export function comparableEvent(input: {
  readonly row: z.infer<typeof rowSchema>
  readonly deed: z.infer<typeof deedSchema>
  readonly product: z.infer<typeof saleProductSchema>
  readonly lane: CompLane
  readonly asOf: string
  readonly program: ProgramFacts
  readonly policy: MarketPolicy
}) {
  const { row, deed, product, lane, asOf, program, policy } = input
  const ageDays = (Date.parse(asOf) - Date.parse(deed.saleDate)) / 86_400_000
  const area = lane === "land" ? product.lotSqft : product.finishedSqft
  const subjectArea = lane === "land" ? program.lotSqft : program.finishedSqft
  return (
    (row.status === "candidate" || row.status === "current-use-mismatch") &&
    row.parcelId !== program.subjectParcelId &&
    deed.eventId === `PBC:OR:${deed.book}:${deed.page}` &&
    deed.parcelIds.length === 1 &&
    deed.parcelIds[0] === row.parcelId &&
    row.priceCents === deed.considerationCents &&
    row.saleDate === deed.saleDate &&
    deed.qualification === "qualified-arm-length" &&
    ageDays >= 0 &&
    ageDays <= policy.lookbackDays &&
    product.eventId === deed.eventId &&
    product.parcelId === row.parcelId &&
    product.asOfSale === deed.saleDate &&
    product.productSourceRef !== deed.recordingRef &&
    product.productSourceRef !== deed.qualificationRef &&
    product.jurisdiction === program.jurisdiction &&
    product.marketArea === program.marketArea &&
    (lane === "land"
      ? product.use === "vacant-land" && product.units === 0 && product.finishedSqft === 0
      : product.use === "completed-single-family" &&
        product.units === 1 &&
        product.finishedSqft > 0) &&
    Math.abs(subjectArea - area) * 10000 <= subjectArea * policy.areaToleranceBps &&
    Math.abs(program.lotSqft - product.lotSqft) * 10000 <= program.lotSqft * policy.areaToleranceBps
  )
}
