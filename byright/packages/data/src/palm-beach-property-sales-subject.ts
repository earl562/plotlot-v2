import { z } from "zod"
import {
  PalmBeachPropertySaleAttributeSchema,
  type PalmBeachPropertySalesHttpClientResult,
  PalmBeachPropertySalesResponseSchema,
  type PalmBeachPropertySalesSubject,
  type PalmBeachSalesSitus,
} from "./palm-beach-property-sales-types.js"

const subjectResponseSchema = PalmBeachPropertySalesResponseSchema.extend({
  exceededTransferLimit: z.boolean().optional(),
  error: z.never().optional(),
})
const subjectAttributesSchema = PalmBeachPropertySaleAttributeSchema.extend({
  PARCEL_NUMBER: z.string().optional(),
  NBHD: z.string().trim().min(1),
})

export function canonicalPalmBeachPcn(value: unknown): string | undefined {
  if (typeof value !== "string") return undefined
  const text = value.trim()
  if (/^\d{17}$/.test(text)) return text
  if (/^\d{2}(?:-\d{2}){4}-\d{3}-\d{4}$/.test(text)) return text.replaceAll("-", "")
  return undefined
}

export function extractPalmBeachPropertySalesSubject(
  pcn: string,
  response: Extract<PalmBeachPropertySalesHttpClientResult, { readonly kind: "json" }>,
  expectedSitus?: PalmBeachSalesSitus,
): PalmBeachPropertySalesSubject {
  const requested = canonicalPalmBeachPcn(pcn)
  if (requested === undefined) return { kind: "blocked", reason: "Invalid Palm Beach subject PCN." }
  const parsed = subjectResponseSchema.safeParse(response.payload)
  if (!parsed.success) {
    return { kind: "blocked", reason: "Palm Beach sales subject payload was not ArcGIS JSON." }
  }
  if (parsed.data.exceededTransferLimit) {
    return { kind: "blocked", reason: "Palm Beach sales subject lookup was incomplete." }
  }
  const [first, ...others] = parsed.data.features
  if (first === undefined) {
    return { kind: "blocked", reason: "Palm Beach sales subject lookup returned no parcel row." }
  }
  if (others.length !== 0) {
    return {
      kind: "blocked",
      code: "sales-subject-ambiguous",
      reason: "Palm Beach sales subject lookup returned multiple rows.",
    }
  }
  const attributes = subjectAttributesSchema.safeParse(first.attributes)
  if (!attributes.success) {
    return { kind: "blocked", reason: "Palm Beach sales subject row was malformed." }
  }
  const { PARID, PARCEL_NUMBER, NBHD } = attributes.data
  if (
    canonicalPalmBeachPcn(PARID) !== requested ||
    (PARCEL_NUMBER !== undefined && canonicalPalmBeachPcn(PARCEL_NUMBER) !== requested)
  ) {
    return {
      kind: "blocked",
      code: "sales-subject-conflict",
      reason: "Palm Beach sales subject PCN did not match the request.",
    }
  }
  if (
    expectedSitus !== undefined &&
    (!sameSitus(attributes.data.SITE_ADDR_STR, expectedSitus.street) ||
      !sameSitus(attributes.data.MUNICIPALITY, expectedSitus.municipality))
  ) {
    return {
      kind: "blocked",
      code: "sales-subject-conflict",
      reason: "Palm Beach sales subject situs did not match the corroborated parcel.",
    }
  }
  return { kind: "found", neighborhood: NBHD, parcelId: PARID }
}

function sameSitus(observed: string | null, expected: string): boolean {
  const normalize = (text: string) => text.trim().replaceAll(/\s+/g, " ").toUpperCase()
  return (
    observed !== null && expected.trim().length > 0 && normalize(observed) === normalize(expected)
  )
}
