import { expect, it } from "vitest"
import { compRange, type SaleEvent } from "../src/index.js"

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
