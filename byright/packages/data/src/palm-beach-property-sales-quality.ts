import type {
  PalmBeachPropertySaleAttributes,
  PalmBeachPropertySalesPurpose,
} from "./palm-beach-property-sales-types.js"

export function comparePalmBeachSaleRowsForPurpose(
  left: PalmBeachPropertySaleAttributes,
  right: PalmBeachPropertySaleAttributes,
  purpose: PalmBeachPropertySalesPurpose,
): number {
  if (purpose !== "resale-comps") {
    return 0
  }
  const leftYear = parsePalmBeachYearBuilt(left.YRBLT) ?? 0
  const rightYear = parsePalmBeachYearBuilt(right.YRBLT) ?? 0
  return rightYear - leftYear
}

export function palmBeachResaleYearBuiltScore(
  row: PalmBeachPropertySaleAttributes,
  purpose: PalmBeachPropertySalesPurpose,
): number {
  if (purpose !== "resale-comps") {
    return 0
  }
  const yearBuilt = parsePalmBeachYearBuilt(row.YRBLT)
  if (yearBuilt === null) {
    return 0
  }
  if (yearBuilt >= 2020) {
    return 12
  }
  if (yearBuilt >= 2015) {
    return 6
  }
  if (yearBuilt < 1990) {
    return -12
  }
  return 0
}

export function isPalmBeachNewConstructionResale(row: PalmBeachPropertySaleAttributes): boolean {
  return (parsePalmBeachYearBuilt(row.YRBLT) ?? 0) >= 2020
}

function parsePalmBeachYearBuilt(value: PalmBeachPropertySaleAttributes["YRBLT"]): number | null {
  if (typeof value === "number") {
    return Number.isSafeInteger(value) && value > 0 ? value : null
  }
  if (typeof value === "string") {
    const parsed = Number.parseInt(value, 10)
    return Number.isSafeInteger(parsed) && parsed > 0 ? parsed : null
  }
  return null
}
