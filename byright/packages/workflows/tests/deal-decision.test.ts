import { expect, it } from "vitest"
import { evaluateDealDecision, prepareDealReview } from "../src/deal-decision.js"
import { syntheticDealScenario as given, type Variant } from "./synthetic-deal-decision.js"
const basis = "e".repeat(64)
async function run(variant: Variant) {
  const { proposal, authority } = given(variant)
  const prepared = await prepareDealReview(proposal, authority)
  return evaluateDealDecision(proposal, {
    ...authority,
    async review(s, h) {
      const a = await authority.review(s, h)
      return a
        ? {
            ...a,
            closures: prepared.closures ?? {
              subject: basis,
              land: basis,
              "finished-sale": basis,
              yield: basis,
              costs: basis,
            },
          }
        : null
    },
  })
}
it("derives separate comp-backed, residual and capped internal ranges without a releasable offer", async () => {
  const result = await run("valid")
  expect(result).toMatchObject({
    blockers: [],
    releaseStatus: "blocked",
    recommendedOffer: null,
    lanes: {
      land: { range: [12600000, 13200000, 13800000] },
      "finished-sale": { range: [59000000, 60000000, 61000000] },
    },
    economics: {
      kind: "positive",
      residual: [19000000, 20000000, 21000000],
      maximum: [19000000, 19500000, 19500000],
    },
  })
  expect(result.lanes.land?.events).toHaveLength(3)
})
it.each([
  "duplicate",
  "wrong-product",
  "missing-cost",
  "partial",
  "no-review",
  "changed",
  "different-subject",
  "discretionary",
] as const)("withholds acquisition range for %s", async (variant) => {
  const result = await run(variant)
  expect(result.economics).toBeNull()
  expect(result.blockers.length).toBeGreaterThan(0)
  if (variant === "wrong-product" || variant === "missing-cost")
    expect(result.lanes.land?.range).toEqual([12600000, 13200000, 13800000])
})
it("subtracts a $10k cost shift once, before applying financing limits", async () => {
  expect((await run("cost-bump")).economics?.residual).toEqual([18000000, 19000000, 20000000])
})
it("distinguishes supported negative economics from absent evidence", async () => {
  expect((await run("no-bid")).economics).toMatchObject({
    kind: "no-bid",
    maximum: [null, null, null],
  })
})
it("counts repeated deed rows once and retains a source-specific duplicate disposition", async () => {
  const r = await run("repeat-row")
  expect(r.lanes.land?.dispositions.map((d) => d.decision)).toEqual([
    "included",
    "included",
    "included",
    "duplicate",
  ])
  expect(r.lanes.land?.events).toHaveLength(3)
  expect(r.economics?.maximum).toEqual([19000000, 19500000, 19500000])
})
it.each([
  ["short-enumeration", "land:retrieval-incomplete"],
  ["missing-deed", "land:ineligible-selection"],
  ["multi-parcel", "land:ineligible-selection"],
  ["stale", "land:ineligible-selection"],
  ["future", "land:ineligible-selection"],
  ["wrong-market", "land:ineligible-selection"],
  ["alias", "land:ineligible-selection"],
  ["wrong-hash", "land:ineligible-selection"],
  ["higher-minimum", "land:insufficient-events"],
  ["mis-scoped", "review-required"],
  ["stale-policy", "subject-or-policy-unavailable"],
  ["exclusion", "land:insufficient-events"],
] as const)("blocks %s without upgrading candidates or fabricating a zero price", async (variant, reason) => {
  const r = await run(variant)
  expect(r.blockers).toContain(reason)
  expect(r.economics).toBeNull()
})
it.each([
  ["no-jurisdiction-proof", "subject-or-policy-unavailable"],
  ["no-yield-proof", "program-not-by-right"],
  ["no-finance-proof", "costs-unavailable"],
  ["same-provenance", "land:ineligible-selection"],
  ["citation-transplant", "subject-or-policy-unavailable"],
  ["correlated-index", "land:retrieval-incomplete"],
  ["unlinked-row", "land:ineligible-selection"],
] as const)("requires the actual scoped citation backing for %s", async (variant, blocker) => {
  const r = await run(variant)
  expect(r.blockers).toContain(blocker)
  expect(r.economics).toBeNull()
  if (variant === "no-yield-proof" || variant === "no-finance-proof")
    expect(r.lanes.land?.range).toEqual([12600000, 13200000, 13800000])
})
it("requires renewed approval of changed financing provenance even when all amounts and input references match", async () => {
  const { proposal, authority } = given("valid")
  const prepared = await prepareDealReview(proposal, authority)
  expect(prepared).not.toHaveProperty("economics")
  expect(prepared).not.toHaveProperty("lanes")
  const r = await evaluateDealDecision(proposal, {
    ...authority,
    async review(s, h) {
      return { ...(await authority.review(s, h)), closures: prepared.closures }
    },
    async cite(s, q) {
      const receipt = await authority.cite(s, q)
      return receipt && q.purpose === "financing"
        ? { ...receipt, rightsRef: "7".repeat(64) }
        : receipt
    },
  })
  expect(r.economics).toBeNull()
  expect(r.blockers).toContain("review-stale:costs")
  expect(r.lanes.land?.range).toEqual([12600000, 13200000, 13800000])
})
