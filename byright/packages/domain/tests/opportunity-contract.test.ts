import { describe, expect, it } from "vitest"
import {
  evaluateOpportunityDecision,
  parseIssuedSupportRegistry,
  parseOpportunityDecisionInput,
  parseOpportunityDecisionProjection,
  productContractProjection,
  productContractProjectionHash,
} from "../src/index.js"
import {
  decisionPayload,
  issuedRegistryPayload,
  supportPayload,
} from "./opportunity-contract-test-support.js"

function evaluate(payload: unknown) {
  return evaluateOpportunityDecision(parseOpportunityDecisionInput(payload), {
    receiptRegistry: parseIssuedSupportRegistry(issuedRegistryPayload()),
    evaluatedAt: new Date("2026-07-25T00:00:00Z"),
  })
}

describe("opportunity decision contract", () => {
  it("releases an accepted decision at its verified ceiling", () => {
    const result = evaluate(decisionPayload())

    expect(result.status).toBe("released")
    expect(result.recommendation).toBe("control")
    expect(result.verifiedCeilingCents).toBe(52_500_000)
    expect(result.release).toBe("released")
  })

  it("keeps a complete unrequested decision provisional", () => {
    const result = evaluate(decisionPayload({ requestedRelease: false }))

    expect(result.status).toBe("provisional")
    expect(result.pricing).toBe("evidence-supported")
    expect(result.release).toBe("eligible")
  })

  it.each([
    ["identity", "ambiguous", "blocked"],
    ["localTruth", "stale", "blocked"],
    ["capacity", "conflict", "blocked"],
    ["market", "thin", "provisional"],
    ["market", "stale", "blocked"],
    ["underwriting", "conflict", "blocked"],
    ["support", "unsupported", "blocked"],
  ])("abstains for %s=%s", (field, value, expectedStatus) => {
    const result = evaluate(decisionPayload({ [field]: value }))

    expect(result.status).toBe(expectedStatus)
    expect(result.verifiedCeilingCents).toBeNull()
    expect(result.recommendation).toBe("abstain")
  })

  it("rejects absent persona inputs", () => {
    const { persona: _persona, ...payload } = decisionPayload()

    expect(() => parseOpportunityDecisionInput(payload)).toThrow()
  })

  it("rejects self-reported readiness", () => {
    expect(() =>
      parseOpportunityDecisionInput({ ...decisionPayload(), readiness: "ready" }),
    ).toThrow()
  })

  it("rejects price without evidence", () => {
    expect(() =>
      parseOpportunityDecisionProjection({
        schemaVersion: "OpportunityDecisionProjectionV1",
        processing: "complete",
        readiness: "blocked",
        pricing: "evidence-supported",
        review: "approved",
        release: "released",
        status: "released",
        recommendation: "control",
        verifiedCeilingCents: 52_500_000,
        evidenceReceiptIds: [],
        blockerCodes: [],
      }),
    ).toThrow()
  })

  it("rejects status widening", () => {
    expect(() =>
      parseOpportunityDecisionProjection({
        schemaVersion: "OpportunityDecisionProjectionV1",
        processing: "complete",
        readiness: "blocked",
        pricing: "unpriced",
        review: "unreviewed",
        release: "blocked",
        status: "released",
        recommendation: "abstain",
        verifiedCeilingCents: null,
        evidenceReceiptIds: [],
        blockerCodes: ["outside-coverage"],
      }),
    ).toThrow()
  })

  it("rejects provisional release and recommendation widening", () => {
    expect(() =>
      parseOpportunityDecisionProjection({
        schemaVersion: "OpportunityDecisionProjectionV1",
        processing: "not-started",
        readiness: "blocked",
        pricing: "unpriced",
        review: "unreviewed",
        release: "eligible",
        status: "provisional",
        recommendation: "control",
        verifiedCeilingCents: null,
        evidenceReceiptIds: [],
        blockerCodes: [],
      }),
    ).toThrow()
  })

  it("blocks a disabled Broward lane despite forged complete support", () => {
    const payload = decisionPayload()
    payload.opportunity.county = "broward"
    payload.opportunity.municipalityLane = "fort-lauderdale"
    payload.support = supportPayload("broward", "fort-lauderdale")

    const result = evaluate(payload)

    expect(result.status).toBe("blocked")
    expect(result.blockerCodes).toEqual(["county-disabled", "support-receipt-unissued"])
  })

  it("rejects opportunity lane-county mismatch", () => {
    const payload = decisionPayload()
    payload.opportunity.county = "broward"

    expect(() => parseOpportunityDecisionInput(payload)).toThrow()
  })

  it("rejects duplicate support receipts and blocks cross-coordinate rebinding", () => {
    const duplicate = decisionPayload()
    duplicate.support.coordinateReceipts[1].evidenceReceiptId =
      duplicate.support.coordinateReceipts[0].evidenceReceiptId
    expect(() => parseOpportunityDecisionInput(duplicate)).toThrow()

    const crossed = decisionPayload()
    crossed.support.coordinateReceipts[0].evidenceReceiptId = `support:miami-dade:miami:decision-release:reviewer-approval:${"b".repeat(64)}`
    const result = evaluate(crossed)
    expect(result.status).toBe("blocked")
    expect(result.blockerCodes).toEqual(["support-receipt-unissued"])
  })

  it("freezes persona, release, external boundaries, and the parity hash", async () => {
    const projection = productContractProjection()

    expect(projection.decisionQuestion).toBe("pursue-or-control-at-verified-ceiling")
    expect(projection.privateBetaPolicy.initialCounty).toBe("miami-dade")
    expect(projection.privateBetaPolicy.disabledCounties).toEqual(["broward", "palm-beach"])
    expect(projection.privateBetaPolicy.countyBooleanImpliesCoverage).toBe(false)
    expect(projection.externalActionBoundary.disabled).toContain("seller-contact")
    await expect(productContractProjectionHash()).resolves.toBe(
      "ab82ad9aaebc10b32535ae89556f772827b00b72ef90a55cec2553b0ddab033f",
    )
  })
})
