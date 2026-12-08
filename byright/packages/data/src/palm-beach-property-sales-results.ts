import { assertNever, candidateScreenLaneLimit, type Comp, CompSchema } from "@byright/domain"
import { createEvidenceSnapshot } from "@byright/evidence"
import { canonicalPalmBeachPcn } from "./palm-beach-property-sales-subject.js"
import {
  comparePalmBeachSaleRowsForPurpose,
  isPalmBeachNewConstructionResale,
  palmBeachResaleYearBuiltScore,
} from "./palm-beach-property-sales-quality.js"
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
  const parsedRows = parsed.data.features.map((feature) =>
    PalmBeachPropertySaleAttributeSchema.safeParse(feature.attributes),
  )
  const transferLimit = parsed.data.exceededTransferLimit
  const discovery: DiscoveryPage = {
    continuation:
      transferLimit === true ? "more" : transferLimit === false ? "terminal" : "unknown",
    rows: parsedRows.map((result) => {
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
      return {
        parcelId,
        saleDate,
        priceCents,
        status:
          !parcelId || !saleDate || !priceCents
            ? "malformed"
            : parcelId === input.subject.parcelId
              ? "subject"
              : matchesPurpose(row, input.lookup.purpose)
                ? "candidate"
                : "current-use-mismatch",
      }
    }),
  }
  const rows = parsedRows
    .flatMap((result) =>
      result.success &&
      (typeof result.data.SALE_DATE !== "number" ||
        Number.isFinite(new Date(result.data.SALE_DATE).getTime()))
        ? [result.data]
        : [],
    )
    .filter((row) => normalizePcn(row.PARID) !== normalizePcn(input.subject.parcelId))
    .filter((row) => matchesPurpose(row, input.lookup.purpose))
    .sort((left, right) => comparePalmBeachSaleRowsForPurpose(left, right, input.lookup.purpose))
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
    sourceName: PALM_BEACH_PROPERTY_SALES_SOURCE_NAME,
    evidence: createEvidence(input, rows),
    comps: rows.map((row, index) => createComp(row, input, index)),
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
    excerpt: `${PALM_BEACH_PROPERTY_SALES_SOURCE_NAME} returned ${rows.length} ${purposeRowLabel(input.lookup.purpose)} for ${input.lookup.address} using ${locationBasisLabel(input)}: ${sample}.`,
  })
}

function createComp(row: PalmBeachPropertySaleAttributes, input: ResultInput, index: number): Comp {
  return CompSchema.parse({
    id: `palm_beach_live_${input.lookup.purpose}_${normalizePcn(row.PARID)}_${formatSaleDate(row.SALE_DATE).replaceAll("-", "")}`,
    lane: input.lookup.purpose === "land-comps" ? "land" : "resale",
    address: formatAddress(row),
    source: PALM_BEACH_PROPERTY_SALES_SOURCE_NAME,
    sourceUrl: input.response.finalUrl,
    retrievedAt: input.capturedAt,
    status: `PBCPAO ${row.PROPERTY_USE} sale`,
    price: { amount: Math.round(row.PRICE), currency: "USD" },
    saleDate: formatSaleDate(row.SALE_DATE),
    assetType: rowAssetType(row, input.lookup.purpose),
    lotAreaSquareFeet: Math.round(row.ACRES * squareFeetPerAcre),
    confidence: index === 0 ? "high" : "medium",
    score: Math.min(
      100,
      Math.max(70, 94 - index * 4 + palmBeachResaleYearBuiltScore(row, input.lookup.purpose)),
    ),
    includeReason: purposeIncludeReason(input.lookup.purpose),
    similarity: {
      location: input.locationBasis === "radius" ? "unknown" : "same-neighborhood",
      productType: productType(row, input.lookup),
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

function productType(
  row: PalmBeachPropertySaleAttributes,
  lookup: PalmBeachPropertySalesLookupInput,
): NonNullable<Comp["similarity"]>["productType"] {
  if (lookup.purpose === "land-comps" || (lookup.maxAllowedUnits ?? 1) <= 1) {
    return "match"
  }
  return isMultiUnitResale(row) ? "match" : "compatible"
}

function isMultiUnitResale(row: PalmBeachPropertySaleAttributes): boolean {
  const propertyUse = row.PROPERTY_USE.toUpperCase()
  return propertyUse.includes("MULTI")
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

function rowAssetType(
  row: PalmBeachPropertySaleAttributes,
  purpose: PalmBeachPropertySalesPurpose,
): string {
  switch (purpose) {
    case "land-comps":
      return "Palm Beach vacant land"
    case "resale-comps":
      if (isPalmBeachNewConstructionResale(row) && isMultiUnitResale(row)) {
        return "Palm Beach new construction multi-family resale"
      }
      if (isPalmBeachNewConstructionResale(row)) {
        return "Palm Beach new construction resale"
      }
      return "Palm Beach residential resale"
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
