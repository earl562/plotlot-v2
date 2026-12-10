import { expect, it } from "vitest"
import { createPalmBeachPropertySalesResult } from "../src/palm-beach-property-sales-results.js"

function resaleScreen(changes: readonly Record<string, unknown>[]) {
  const subject = "9".repeat(17)
  return createPalmBeachPropertySalesResult({
    capturedAt: "2026-03-01T12:00:00Z",
    subject: { kind: "found", parcelId: subject, neighborhood: "N" },
    lookup: {
      parcelId: subject,
      address: "SYNTHETIC",
      purpose: "resale-comps",
      maxAllowedUnits: 1,
    },
    response: {
      kind: "json",
      statusCode: 200,
      finalUrl: "https://synthetic.invalid/query",
      payload: {
        features: changes.map((change, index) => ({
          attributes: {
            PARID: String(index + 1).padStart(17, "0"),
            SITE_ADDR_STR: "TEST SALE " + index,
            MUNICIPALITY: null,
            NBHD: "N",
            ACRES: 1,
            SALE_DATE: "2026-03-01",
            PRICE: 150000,
            PROPERTY_USE: "MULTI FAMILY",
            YRBLT: 2027,
            LAND_MARKET: 100,
            IMPRV_MRKT: 200,
            MONTHS_SINCE_SALE: 0,
            ...change,
          },
        })),
      },
    },
  })
}

it("returns only completed, identifiable sales in both the screen and its evidence excerpt", () => {
  const result = resaleScreen([
    { PARID: "bad-id" },
    { SALE_DATE: "2026-02-30" },
    { SALE_DATE: "2026-03-02" },
    { PRICE: 150000.123 },
    { SALE_DATE: Date.UTC(2026, 2, 1) },
  ])
  expect(result.kind).toBe("found")
  if (result.kind !== "found") throw new Error("The valid same-day closing must survive")
  expect(result.comps.map((row) => row.address)).toEqual(["TEST SALE 4, Palm Beach County, FL"])
  expect(result.evidence.excerpt).toContain("TEST SALE 4")
  expect(result.evidence.excerpt).not.toMatch(/TEST SALE [0-3]/)
  expect(result.discovery?.rows.map((row) => row.status)).toEqual([
    "malformed",
    "malformed",
    "malformed",
    "malformed",
    "candidate",
  ])
})

it("never turns today's property use or year built into verified sale-time product evidence", () => {
  const result = resaleScreen([{}, { PROPERTY_USE: "SINGLE FAMILY", YRBLT: 2024 }])
  expect(result.kind).toBe("found")
  if (result.kind !== "found")
    throw new Error("Valid candidates should remain available for review")
  expect(result.comps).toHaveLength(2)
  for (const row of result.comps) {
    expect(row.similarity?.productType).toBe("unknown")
    expect(row.confidence).toBe("review")
    expect(row.assetType).not.toMatch(/new construction/i)
  }
})

it("retains excluded and beyond-display rows without inventing recording or at-sale evidence", () => {
  const subject = "9".repeat(17)
  const features = [
    subject,
    ...Array.from({ length: 12 }, (_, i) => String(i).padStart(17, "0")),
  ].map((PARID) => ({
    attributes: {
      PARID,
      SITE_ADDR_STR: "PRIVATE",
      MUNICIPALITY: null,
      NBHD: "N",
      ACRES: 1,
      SALE_DATE: "2026-01-12",
      PRICE: 100001.25,
      PROPERTY_USE: "VACANT",
      YRBLT: null,
      LAND_MARKET: 1,
      IMPRV_MRKT: 0,
      MONTHS_SINCE_SALE: 2,
    },
  }))
  const result = createPalmBeachPropertySalesResult({
    capturedAt: "2026-02-01T00:00:00Z",
    subject: { kind: "found", parcelId: subject, neighborhood: "N" },
    lookup: { parcelId: subject, address: "PRIVATE", purpose: "land-comps" },
    response: {
      kind: "json",
      statusCode: 200,
      finalUrl: "https://invalid.test",
      payload: { features: [{ attributes: null }, ...features] },
    },
  })
  expect(result.kind).toBe("found")
  if (result.kind !== "found") throw new Error("Expected display fixture")
  expect(result.comps).toHaveLength(10)
  expect(result.discovery?.rows).toHaveLength(14)
  expect(result.discovery?.rows.map((row) => row.status).slice(0, 3)).toEqual([
    "malformed",
    "subject",
    "candidate",
  ])
  expect(result.discovery?.rows.at(-1)).toEqual({
    status: "candidate",
    parcelId: "00000000000000011",
    saleDate: "2026-01-12",
    priceCents: 10000125,
  })
  expect(JSON.stringify(result.discovery)).not.toContain("PRIVATE")
})

it("does not certify a terminal empty page when ArcGIS also returns an error", () => {
  const result = createPalmBeachPropertySalesResult({
    capturedAt: "2026-01-01T00:00:00Z",
    subject: { kind: "found", parcelId: "9".repeat(17), neighborhood: "N" },
    lookup: { parcelId: "9".repeat(17), address: "PRIVATE", purpose: "land-comps" },
    response: {
      kind: "json",
      statusCode: 200,
      finalUrl: "https://invalid.test",
      payload: { features: [], exceededTransferLimit: false, error: { code: 400 } },
    },
  })
  expect(result.discovery).toBeUndefined()
})
