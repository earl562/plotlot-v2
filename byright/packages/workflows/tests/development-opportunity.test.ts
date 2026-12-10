import { expect, it } from "vitest"
import { PlotLotProtocolClient } from "@byright/contracts"
import { analyzeDevelopmentOpportunity, type OpportunityAnalysis } from "@byright/workflows"
import {
  address,
  city,
  command,
  feature,
  given,
  parcel,
  pcn,
  program,
  rule,
  zoning,
} from "./synthetic-opportunity.js"

it.each([
  ["address", { ...parcel, address: "CONTRADICTORY" }],
  ["PCN", { ...parcel, parcelId: "7".repeat(17) }],
  ["county", { ...parcel, county: "broward" }],
  ["municipality", { ...parcel, municipality: "CONTRADICTORY" }],
  ["state", { ...parcel, state: "NC" }],
] as const)("stops every later observation on a conflicting %s", async (_label, row) => {
  const { calls, ports } = given({ parcelRows: [row] })
  const result = await analyzeDevelopmentOpportunity(command, ports)
  expect(calls).toEqual(["parcel"])
  expect(result).toMatchObject({
    code: "identity-conflict",
    trace: ["identity"],
    pricingStatus: "unpriced",
    releaseStatus: "blocked",
  })
})

it.each([
  ["absent identity", { parcelRows: [] }, "identity-unavailable", ["parcel"]],
  ["ambiguous identity", { parcelRows: [parcel, parcel] }, "identity-ambiguous", ["parcel"]],
  [
    "neighbor zoning",
    { zoningRow: { ...zoning, parcelId: "7".repeat(17) } },
    "local-truth-unavailable",
    ["parcel", "zoning"],
  ],
  [
    "different district",
    { ruleRow: { ...rule, district: "OTHER" } },
    "legal-capacity-unavailable",
    ["parcel", "zoning", "rule"],
  ],
  [
    "wrong program",
    { programRow: { ...program, id: "program_other" } },
    "program-ineligible",
    ["parcel", "zoning", "rule", "program"],
  ],
  [
    "over capacity",
    { programRow: { ...program, units: 2 } },
    "program-ineligible",
    ["parcel", "zoning", "rule", "program"],
  ],
  [
    "fabricated readiness",
    { programRow: { ...program, pricingReadiness: "valuation-ready" } },
    "program-ineligible",
    ["parcel", "zoning", "rule", "program"],
  ],
] as const)("does not enter later stages with %s", async (_label, options, code, expectedCalls) => {
  const { calls, ports } = given(options)
  const result = await analyzeDevelopmentOpportunity(command, ports)
  expect(result.code).toBe(code)
  expect(calls).toEqual(expectedCalls)
})

it("does not perform unrequested discovery or use the Palm Beach source for another county", async () => {
  for (const [request, expected, code] of [
    [
      { ...command, requested_fact_families: ["property-identity"] },
      ["parcel"],
      "requested-scope-complete",
    ],
    [
      { ...command, opportunity: { ...command.opportunity, county: "gaston" } },
      [],
      "unsupported-scope",
    ],
  ] as const) {
    const { calls, ports } = given()
    const result = await analyzeDevelopmentOpportunity(request, ports)
    expect(result.code).toBe(code)
    expect(calls).toEqual(expected)
  }
})

it("blocks ambiguous sales subjects before either lane reads neighborhood records", async () => {
  const { calls, ports } = given({ subjects: [feature(pcn), feature(pcn)] })
  const result = await analyzeDevelopmentOpportunity(command, ports)
  expect(calls).toEqual(["parcel", "zoning", "rule", "program", "subject"])
  expect(result).toMatchObject({
    code: "sales-subject-ambiguous",
    salesAttempts: [{ lane: "land", operation: "subject", status: "received" }],
    stages: { marketEvidence: "blocked", underwriting: "not-started" },
    verifiedCompCount: 0,
  })
})

it("runs the generated create command through candidate review without qualifying, pricing or releasing its records", async () => {
  const { calls, ports } = given()
  let result: OpportunityAnalysis | undefined
  const observed = Symbol("offline observation ended; no protocol acceptance issued")
  const client = new PlotLotProtocolClient({
    async request({ method, path, body }) {
      if (method !== "POST" || path !== "/api/v1/engine/opportunities")
        throw new TypeError("Unexpected generated operation")
      result = await analyzeDevelopmentOpportunity(body, ports)
      // This test-only transport never issues a synthetic acceptance or registers a route.
      throw observed
    },
  })
  await expect(client.createOpportunity(command)).rejects.toBe(observed)
  expect(calls).toEqual([
    "parcel",
    "zoning",
    "rule",
    "program",
    "subject",
    "neighborhood",
    "subject",
    "neighborhood",
  ])
  expect(result).toMatchObject({
    code: "candidate-review-required",
    executionScope: "candidate-screen-only",
    legalCapacityStatus: "not-adjudicated",
    trace: ["identity", "localTruth", "legalCapacity", "developmentPrograms", "marketEvidence"],
    candidateCounts: { land: 1, "finished-sale": 1 },
    salesAttempts: [
      { lane: "land", operation: "subject", status: "received" },
      { lane: "land", operation: "neighborhood", status: "received" },
      { lane: "finished-sale", operation: "subject", status: "received" },
      { lane: "finished-sale", operation: "neighborhood", status: "received" },
    ],
    verifiedCompCount: 0,
    pricingStatus: "unpriced",
    decision: "review",
    releaseStatus: "blocked",
    stages: { marketEvidence: "completed", underwriting: "not-started", review: "not-started" },
  })
  const report = JSON.stringify(result)
  for (const withheld of [
    pcn,
    address,
    city,
    "SYNTHETIC",
    "synthetic.invalid",
    "token_test",
    "valuation-ready",
    "live",
  ])
    expect(report).not.toContain(withheld)
})

it("keeps a missing finished-product lane blocked even with land candidates", async () => {
  const { ports } = given({ sales: [feature("8".repeat(17))] })
  expect(await analyzeDevelopmentOpportunity(command, ports)).toMatchObject({
    code: "sales-unavailable",
    candidateCounts: { land: 1, "finished-sale": 0 },
    pricingStatus: "unpriced",
    releaseStatus: "blocked",
  })
})
