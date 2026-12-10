import { assertNever, candidateScreenLaneLimit, type Comp, CompSchema } from "@byright/domain"
import { createEvidenceSnapshot } from "@byright/evidence"
import { canonicalPalmBeachPcn } from "./palm-beach-property-sales-subject.js"
import {
  PALM_BEACH_PROPERTY_SALES_SOURCE_NAME,
  type DiscoveryPage,
  PalmBeachPropertySaleAttributeSchema,
  type PalmBeachPropertySaleAttributes,
  type PalmBeachPropertySalesHttpClientResult,
  type PalmBeachPropertySalesLookupInput,
  type PalmBeachPropertySalesPurpose,
  PalmBeachPropertySalesResponseSchema,
  type PalmBeachPropertySalesResult,
  type PalmBeachPropertySalesSubject,
} from "./palm-beach-property-sales-types.js"

export { extractPalmBeachPropertySalesSubject } from "./palm-beach-property-sales-subject.js"

type ResultInput = {
  readonly capturedAt: string
  readonly locationBasis?: "neighborhood" | "radius"
  readonly lookup: PalmBeachPropertySalesLookupInput
  readonly response: Extract<PalmBeachPropertySalesHttpClientResult, { readonly kind: "json" }>
  readonly subject: Extract<PalmBeachPropertySalesSubject, { readonly kind: "found" }>
}

const squareFeetPerAcre = 43_560

export function createPalmBeachPropertySalesResult(
  input: ResultInput,
): PalmBeachPropertySalesResult {
  const parsed = PalmBeachPropertySalesResponseSchema.safeParse(input.response.payload)
  if (
    !parsed.success ||
    !Number.isInteger(input.response.statusCode) ||
    input.response.statusCode < 200 ||
    input.response.statusCode >= 300
  ) {
    return { kind: "blocked", reason: "Palm Beach sales payload was not ArcGIS JSON." }
  }
  const rows: PalmBeachPropertySaleAttributes[] = []
  const asOfDay = input.capturedAt.slice(0, 10)
  const subjectPcn = canonicalPalmBeachPcn(input.subject.parcelId)
  const transferLimit = parsed.data.exceededTransferLimit
  const discovery: DiscoveryPage = {
    continuation:
      transferLimit === true ? "more" : transferLimit === false ? "terminal" : "unknown",
    rows: parsed.data.features.map((feature) => {
      const result = PalmBeachPropertySaleAttributeSchema.safeParse(feature.attributes)
      if (!result.success)
        return { status: "malformed", parcelId: null, saleDate: null, priceCents: null }
      const row = result.data
      const parcelId = canonicalPalmBeachPcn(row.PARID) ?? null
      const day =
        typeof row.SALE_DATE === "number" && Number.isFinite(new Date(row.SALE_DATE).getTime())
          ? new Date(row.SALE_DATE).toISOString().slice(0, 10)
          : row.SALE_DATE
      const date =
        typeof day === "string" && /^\d{4}-\d\d-\d\d$/.test(day)
          ? new Date(day + "T00:00:00Z")
          : null
      const saleDate =
        date && Number.isFinite(date.getTime()) && date.toISOString().slice(0, 10) === day
          ? String(day)
          : null
      const price = /^(\d{1,12})(?:\.(\d{1,2}))?$/.exec(String(row.PRICE))
      const priceCents = price
        ? Number(price[1]) * 100 + Number((price[2] ?? "").padEnd(2, "0"))
        : null
      const facts = { parcelId, saleDate, priceCents }
      if (!parcelId || !saleDate || saleDate > asOfDay || !priceCents)
        return { ...facts, status: "malformed" }
      if (parcelId === subjectPcn) return { ...facts, status: "subject" }
      if (!matchesPurpose(row, input.lookup.purpose))
        return { ...facts, status: "current-use-mismatch" }
      rows.push({ ...row, PARID: parcelId, SALE_DATE: saleDate })
      return { ...facts, status: "candidate" }
    }),
  }
  const display = rows
    .sort(
      (a, b) =>
        String(b.SALE_DATE).localeCompare(String(a.SALE_DATE)) || a.PARID.localeCompare(b.PARID),
    )
    .slice(0, candidateScreenLaneLimit)
  if (rows.length === 0) {
    return {
      kind: "blocked",
      discovery,
      reason: `${PALM_BEACH_PROPERTY_SALES_SOURCE_NAME} returned 0 ${purposeRowLabel(input.lookup.purpose)}.`,
    }
  }
  return {
    kind: "found",
    discovery,
    hasCurrentMultiUnitUse: display.some((row) => row.PROPERTY_USE.toUpperCase().includes("MULTI")),
    sourceName: PALM_BEACH_PROPERTY_SALES_SOURCE_NAME,
    evidence: createEvidence(input, display),
    comps: display.map((row) => createComp(row, input)),
  }
}

function matchesPurpose(
  row: PalmBeachPropertySaleAttributes,
  purpose: PalmBeachPropertySalesPurpose,
): boolean {
  switch (purpose) {
    case "land-comps":
      return isVacantLandSale(row)
    case "resale-comps":
      return isImprovedResidentialSale(row)
    default:
      return assertNever(purpose)
  }
}

function isVacantLandSale(row: PalmBeachPropertySaleAttributes): boolean {
  return row.PROPERTY_USE.toUpperCase().includes("VACANT") && row.IMPRV_MRKT === 0
}

function isImprovedResidentialSale(row: PalmBeachPropertySaleAttributes): boolean {
  const use = row.PROPERTY_USE.toUpperCase()
  return row.IMPRV_MRKT > 0 && (use.includes("SINGLE FAMILY") || use.includes("MULTI"))
}

function createEvidence(input: ResultInput, rows: readonly PalmBeachPropertySaleAttributes[]) {
  const sample = rows
    .slice(0, 3)
    .map(
      (row) =>
        `${formatAddress(row)} ${formatSaleDate(row.SALE_DATE)} $${row.PRICE.toLocaleString("en-US")}`,
    )
    .join("; ")
  return createEvidenceSnapshot({
    id: `ev_palm_beach_${normalizePcn(input.lookup.parcelId)}_${input.lookup.purpose.replaceAll("-", "_")}`,
    title: `Palm Beach ${purposeTitle(input.lookup.purpose)} evidence`,
    sourceName: PALM_BEACH_PROPERTY_SALES_SOURCE_NAME,
    sourceUrl: input.response.finalUrl,
    sourceMode: "live",
    trustLabel: "live",
    capturedAt: input.capturedAt,
    excerpt: `Showing ${rows.length} ${purposeRowLabel(input.lookup.purpose)} for ${input.lookup.address} using ${locationBasisLabel(input)}. Current assessor use only; product at sale is unverified. Sample: ${sample}.`,
  })
}

function createComp(row: PalmBeachPropertySaleAttributes, input: ResultInput): Comp {
  return CompSchema.parse({
    id: `palm_beach_live_${input.lookup.purpose}_${normalizePcn(row.PARID)}_${formatSaleDate(row.SALE_DATE).replaceAll("-", "")}`,
    lane: input.lookup.purpose === "land-comps" ? "land" : "resale",
    address: formatAddress(row),
    source: PALM_BEACH_PROPERTY_SALES_SOURCE_NAME,
    sourceUrl: input.response.finalUrl,
    retrievedAt: input.capturedAt,
    status: `Sale candidate; current PBCPAO use: ${row.PROPERTY_USE}`,
    price: { amount: Math.round(row.PRICE), currency: "USD" },
    saleDate: formatSaleDate(row.SALE_DATE),
    assetType: `Current assessor use: ${row.PROPERTY_USE}; use at sale unverified`,
    lotAreaSquareFeet: Math.round(row.ACRES * squareFeetPerAcre),
    confidence: "review",
    score: 0,
    includeReason: purposeIncludeReason(input.lookup.purpose),
    similarity: {
      location: input.locationBasis === "radius" ? "unknown" : "same-neighborhood",
      productType: "unknown",
      zoning: "unknown",
      visualEvidence: "not-required",
    },
  })
}

function locationBasisLabel(input: ResultInput): string {
  return input.locationBasis === "radius"
    ? "a bounded spatial radius pending per-row distance verification"
    : `neighborhood ${input.subject.neighborhood}`
}

function formatAddress(row: PalmBeachPropertySaleAttributes): string {
  return `${row.SITE_ADDR_STR}, ${toTitleCase(row.MUNICIPALITY ?? "Palm Beach County")}, FL`
}

function formatSaleDate(value: string | number): string {
  if (typeof value === "number") {
    return new Date(value).toISOString().slice(0, 10)
  }
  const parsed = new Date(value)
  return Number.isNaN(parsed.getTime()) ? value : parsed.toISOString().slice(0, 10)
}

function purposeRowLabel(purpose: PalmBeachPropertySalesPurpose): string {
  switch (purpose) {
    case "land-comps":
      return "vacant-land sale rows"
    case "resale-comps":
      return "improved residential sale rows"
    default:
      return assertNever(purpose)
  }
}

function purposeTitle(purpose: PalmBeachPropertySalesPurpose): string {
  switch (purpose) {
    case "land-comps":
      return "land comp"
    case "resale-comps":
      return "resale comp"
    default:
      return assertNever(purpose)
  }
}

function purposeIncludeReason(purpose: PalmBeachPropertySalesPurpose): string {
  switch (purpose) {
    case "land-comps":
      return "Official Palm Beach Property Appraiser sale row matched vacant-land comp filters."
    case "resale-comps":
      return "Official Palm Beach Property Appraiser sale row matched improved residential comp filters."
    default:
      return assertNever(purpose)
  }
}

function toTitleCase(value: string): string {
  return value
    .toLowerCase()
    .split(" ")
    .filter((part) => part.length > 0)
    .map((part) => `${part[0]?.toUpperCase() ?? ""}${part.slice(1)}`)
    .join(" ")
}

function normalizePcn(value: string): string {
  return value.replace(/\D/g, "")
}
