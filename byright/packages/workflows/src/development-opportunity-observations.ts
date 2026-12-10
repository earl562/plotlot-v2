import { z } from "zod"
import { canonicalPalmBeachPcn } from "@byright/data"
import type { ReadKey, StageResolution } from "./development-opportunity-stages.js"

const text = z.string().trim().min(1).max(400)
const positive = z.number().positive().max(1_000_000_000)
const jurisdiction = { county: text, municipality: text }
const observedParcel = z.strictObject({
  ...jurisdiction,
  parcelId: text,
  address: text,
  state: text,
  lotAreaSquareFeet: positive,
  evidenceId: text,
})
const observedZoning = z.strictObject({
  ...jurisdiction,
  parcelId: text,
  district: text,
  evidenceId: text,
})
const observedRule = z.strictObject({
  ...jurisdiction,
  district: text,
  permittedProduct: text,
  minimumLotAreaPerUnit: positive,
  evidenceId: text,
})
const proposedProgram = z.strictObject({
  id: text,
  strategy: z.literal("build-to-sell"),
  product: text,
  units: z.number().int().positive().max(10000),
})

type Parcel = z.infer<typeof observedParcel>
type Zoning = z.infer<typeof observedZoning>
type Capacity = { readonly permittedProduct: string; readonly maxUnits: number }

function normalized(text: string) {
  return text.trim().replaceAll(/\s+/g, " ").toUpperCase()
}
function sameJurisdiction(
  key: ReadKey,
  row: { readonly county: string; readonly municipality: string },
) {
  return row.county === key.county && normalized(row.municipality) === normalized(key.municipality)
}

export function reconcileIdentity(
  key: ReadKey,
  address: string,
  rows: unknown,
): StageResolution<Parcel> {
  // The parcel reader distinguishes an unavailable source from a conflicting or ambiguous
  // county response. Only these finite negative observations may short-circuit identity.
  const abstention = z
    .strictObject({
      code: z.enum(["identity-unavailable", "identity-conflict", "identity-ambiguous"]),
    })
    .safeParse(rows)
  if (abstention.success) return { kind: "blocked", code: abstention.data.code }
  if (!Array.isArray(rows) || rows.length === 0)
    return { kind: "blocked", code: "identity-unavailable" }
  if (rows.length !== 1) return { kind: "blocked", code: "identity-ambiguous" }
  const result = observedParcel.safeParse(rows[0])
  if (!result.success) return { kind: "blocked", code: "identity-unavailable" }
  const parcel = result.data
  const [street, city, region, ...extra] = parcel.address.split(",")
  if (
    !sameJurisdiction(key, parcel) ||
    parcel.state !== "FL" ||
    key.parcelId !== canonicalPalmBeachPcn(parcel.parcelId) ||
    normalized(parcel.address) !== normalized(address) ||
    !street?.trim() ||
    extra.length > 0 ||
    (city !== undefined && normalized(city) !== normalized(key.municipality)) ||
    (region !== undefined && !/^FL(?: \d{5}(?:-\d{4})?)?$/.test(normalized(region)))
  ) {
    return { kind: "blocked", code: "identity-conflict" }
  }
  return { kind: "resolved", value: parcel }
}

export function resolveLocalTruth(key: ReadKey, row: unknown): StageResolution<Zoning> {
  const parsed = observedZoning.safeParse(row)
  if (
    !parsed.success ||
    !sameJurisdiction(key, parsed.data) ||
    canonicalPalmBeachPcn(parsed.data.parcelId) !== key.parcelId
  )
    return { kind: "blocked", code: "local-truth-unavailable" }
  return { kind: "resolved", value: parsed.data }
}

// A dimensional screen from a supplied rule, not a legal opinion or a promoted by-right program.
export function deriveLegalCapacity(
  context: { readonly key: ReadKey; readonly parcel: Parcel; readonly zoning: Zoning },
  row: unknown,
): StageResolution<Capacity> {
  const parsed = observedRule.safeParse(row)
  if (
    !parsed.success ||
    !sameJurisdiction(context.key, parsed.data) ||
    context.zoning.district !== parsed.data.district
  )
    return { kind: "blocked", code: "legal-capacity-unavailable" }
  return {
    kind: "resolved",
    value: {
      permittedProduct: parsed.data.permittedProduct,
      maxUnits: Math.floor(context.parcel.lotAreaSquareFeet / parsed.data.minimumLotAreaPerUnit),
    },
  }
}

export function validateDevelopmentPrograms(
  request: { readonly id: string; readonly strategy: string },
  capacity: Capacity,
  row: unknown,
): StageResolution<z.infer<typeof proposedProgram>> {
  const parsed = proposedProgram.safeParse(row)
  if (
    !parsed.success ||
    parsed.data.id !== request.id ||
    parsed.data.strategy !== request.strategy ||
    parsed.data.product !== "single-family" ||
    parsed.data.product !== capacity.permittedProduct ||
    parsed.data.units !== 1 ||
    parsed.data.units > capacity.maxUnits
  )
    return { kind: "blocked", code: "program-ineligible" }
  return { kind: "resolved", value: parsed.data }
}
