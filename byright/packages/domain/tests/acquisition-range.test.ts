import { execFileSync } from "node:child_process"
import { fileURLToPath } from "node:url"
import { expect, it } from "vitest"
import { compRange, fixedAcquisitionRange, type SaleEvent } from "../src/index.js"

const event = (priceCents: number, areaSqft: number): SaleEvent => ({
  eventId: "synthetic",
  parcelId: "1".repeat(17),
  sourcePageRef: "1".repeat(64),
  pageRow: 0,
  saleDate: "2026-01-01",
  priceCents,
  areaSqft,
  transactionRef: "2".repeat(64),
  productRef: "3".repeat(64),
})
it("rounds the final quartile, not each fractional normalized comp", () => {
  // Three subject sqft: comps normalize to exactly 3 and 4.5 cents. Q1/median/Q3 = 3.375/3.75/4.125.
  expect(compRange([event(3, 2), event(1, 1)], 3)).toEqual([3, 4, 4])
})
it("does not emit imprecise cents even if the normalized values exceed the wire integer range", () => {
  expect(compRange([event(1_000_000_000_000, 1), event(999_999_999_999, 1)], 1_000_000)).toBeNull()
})

it("reproduces independent exact-cents quartiles, residuals and borrowing caps", () => {
  type Case = {
    subject: number
    sales: [number, number][]
    costs: [number, number, number, number, number, number, number, number]
    profit: number
    cap: number
    land: number[] | null
    sellout: number[] | null
    economics: {
      kind: string
      residual: number[]
      maximum: (number | null)[]
      nonLandCents: number
    } | null
  }
  const script = fileURLToPath(new URL("./acquisition_oracle.py", import.meta.url))
  const cases: Case[] = JSON.parse(execFileSync("python3", ["-I", script], { encoding: "utf8" }))
  expect(cases.length).toBeGreaterThan(60)
  const money = (cents: number) => ({ cents, basisRef: "a".repeat(64) })
  const observed = new Set<string>()
  for (const [i, c] of cases.entries()) {
    const sales = c.sales.map(([price, area]) => event(price, area))
    expect(compRange(sales, c.subject), `land case ${i}`).toEqual(c.land)
    const sellout = compRange(sales, null)
    expect(sellout, `finished case ${i}`).toEqual(c.sellout)
    if (!sellout) continue
    const [hard, soft, site, permits, contingency, selling, carry, financing] = c.costs
    const result = fixedAcquisitionRange(sellout, {
      kind: "fixed-one-home-costs.v1",
      programRef: "b".repeat(64),
      currency: "USD",
      termMonths: 12,
      effectiveFrom: "2026-01-01",
      expiresOn: "2026-12-31",
      financeBasis: "fixed-charges-for-term",
      profitBasis: "fixed-dollar",
      hard: money(hard),
      soft: money(soft),
      site: money(site),
      permits: money(permits),
      contingency: money(contingency),
      selling: money(selling),
      carry: money(carry),
      financing: money(financing),
      profit: money(c.profit),
      financingCeiling: money(c.cap),
    })
    if (!c.economics) throw new Error(`Missing independent economics in case ${i}`)
    expect(result, `economics case ${i}`).toMatchObject(c.economics)
    observed.add(result.kind)
  }
  expect([...observed].sort()).toEqual(["mixed", "no-bid", "positive"])
})
