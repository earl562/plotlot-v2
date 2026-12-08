import { describe, expect, it } from "vitest"
import {
  applySupportPromotion,
  buildInitialSupportLedger,
  parseIssuedSupportRegistry,
  parseSupportPromotionRequest,
  productContractProjectionHash,
  SupportLedgerEntrySchema,
} from "../src/index.js"
import { issuedRegistryPayload, supportPayload } from "./opportunity-contract-test-support.js"

const RECEIPT = supportPayload().coordinateReceipts[0].evidenceReceiptId
const CONTEXT = {
  receiptRegistry: parseIssuedSupportRegistry(issuedRegistryPayload()),
  evaluatedAt: new Date("2026-07-25T00:00:00Z"),
}

function promote(
  ledger: Parameters<typeof applySupportPromotion>[0],
  request: Parameters<typeof applySupportPromotion>[1],
) {
  return applySupportPromotion(ledger, request, CONTEXT)
}

describe("municipality support ledger", () => {
  it("inventories five counties without changing the paired default contract", async () => {
    const ledger = buildInitialSupportLedger("five-county-candidates")
    expect(ledger).toHaveLength(110)
    expect(new Set(ledger.map((row) => row.county))).toEqual(
      new Set(["miami-dade", "broward", "palm-beach", "mecklenburg", "gaston"]),
    )
    expect(ledger.filter((row) => !["mecklenburg", "gaston"].includes(row.county))).toEqual(
      buildInitialSupportLedger(),
    )
    expect(
      new Set(ledger.map((row) => [row.municipalityLane, row.workflow, row.factFamily].join(":")))
        .size,
    ).toBe(110)
    const miamiFacts = ledger.filter((row) => row.municipalityLane === "miami")
    for (const [county, municipalityLane] of [
      ["mecklenburg", "charlotte"],
      ["gaston", "gastonia"],
    ]) {
      expect(ledger.filter((row) => row.county === county)).toEqual(
        miamiFacts.map((row) => ({
          ...row,
          county,
          municipalityLane,
          status: "unsupported",
          evidenceReceiptIds: [],
        })),
      )
    }
    await expect(productContractProjectionHash()).resolves.toBe(
      "ab82ad9aaebc10b32535ae89556f772827b00b72ef90a55cec2553b0ddab033f",
    )
  })

  it("validates candidate geography and never treats inventory as permission or evidence", () => {
    const row = {
      ...buildInitialSupportLedger()[0],
      county: "mecklenburg",
      municipalityLane: "charlotte",
    }
    expect(SupportLedgerEntrySchema.safeParse(row).success).toBe(true)
    for (const county of ["gaston", "san-diego"]) {
      expect(SupportLedgerEntrySchema.safeParse({ ...row, county }).success).toBe(false)
    }
    const request = parseSupportPromotionRequest({
      schemaVersion: "SupportPromotionRequestV1",
      county: row.county,
      municipalityLane: row.municipalityLane,
      workflow: "opportunity-intake",
      factFamily: "property-identity",
      evidenceReceiptIds: [RECEIPT],
    })
    const ledger = buildInitialSupportLedger("five-county-candidates")
    expect(() => promote(ledger, request)).toThrow("county is not enabled")
    expect(() =>
      applySupportPromotion(ledger, request, { ...CONTEXT, enabledCounties: ["mecklenburg"] }),
    ).toThrow("support receipt is rebound")
  })

  it("lists every lane, workflow, and fact family as unsupported initially", () => {
    const ledger = buildInitialSupportLedger()
    const coordinates = new Set(
      ledger.map((entry) => [entry.municipalityLane, entry.workflow, entry.factFamily].join(":")),
    )

    expect(ledger).toHaveLength(90)
    expect(coordinates).toHaveLength(90)
    expect(new Set(ledger.map((entry) => entry.municipalityLane))).toEqual(
      new Set([
        "miami",
        "miami-gardens",
        "unincorporated-miami-dade",
        "fort-lauderdale",
        "miramar",
        "hollywood",
        "west-palm-beach",
        "boca-raton",
        "unincorporated-palm-beach-loxahatchee",
      ]),
    )
    expect(ledger.every((entry) => entry.status === "unsupported")).toBe(true)
    expect(ledger.every((entry) => entry.evidenceReceiptIds.length === 0)).toBe(true)
  })

  it("rejects a county-level promotion boolean", () => {
    expect(() =>
      parseSupportPromotionRequest({
        schemaVersion: "SupportPromotionRequestV1",
        county: "miami-dade",
        municipalityLane: "miami",
        workflow: "opportunity-intake",
        factFamily: "property-identity",
        evidenceReceiptIds: [RECEIPT],
        countyEnabled: true,
      }),
    ).toThrow()
  })

  it("promotes only one coordinate with an evidence receipt", () => {
    const promoted = promote(
      buildInitialSupportLedger(),
      parseSupportPromotionRequest({
        schemaVersion: "SupportPromotionRequestV1",
        county: "miami-dade",
        municipalityLane: "miami",
        workflow: "opportunity-intake",
        factFamily: "property-identity",
        evidenceReceiptIds: [RECEIPT],
      }),
    )

    expect(promoted.filter((entry) => entry.status === "supported")).toHaveLength(1)
    expect(promoted.find((entry) => entry.status === "supported")).toMatchObject({
      municipalityLane: "miami",
      evidenceReceiptIds: [RECEIPT],
    })
  })

  it("rejects promotion without an evidence receipt", () => {
    expect(() =>
      parseSupportPromotionRequest({
        schemaVersion: "SupportPromotionRequestV1",
        county: "miami-dade",
        municipalityLane: "miami",
        workflow: "opportunity-intake",
        factFamily: "property-identity",
        evidenceReceiptIds: [],
      }),
    ).toThrow()
  })

  it("rejects disabled county and lane-county mismatch", () => {
    const broward = {
      schemaVersion: "SupportPromotionRequestV1",
      county: "broward",
      municipalityLane: "fort-lauderdale",
      workflow: "opportunity-intake",
      factFamily: "property-identity",
      evidenceReceiptIds: [
        `support:broward:fort-lauderdale:opportunity-intake:property-identity:${"b".repeat(64)}`,
      ],
    }
    expect(() =>
      promote(buildInitialSupportLedger(), parseSupportPromotionRequest(broward)),
    ).toThrow("county is not enabled")
    expect(() => parseSupportPromotionRequest({ ...broward, municipalityLane: "miami" })).toThrow()
  })

  it("rejects duplicates and conflicting repromotion while allowing idempotency", () => {
    const ledger = buildInitialSupportLedger()
    const request = parseSupportPromotionRequest({
      schemaVersion: "SupportPromotionRequestV1",
      county: "miami-dade",
      municipalityLane: "miami",
      workflow: "opportunity-intake",
      factFamily: "property-identity",
      evidenceReceiptIds: [RECEIPT],
    })
    expect(() => promote([...ledger, ledger[0]], request)).toThrow("duplicate support coordinate")
    expect(() =>
      promote(ledger, {
        ...request,
        evidenceReceiptIds: [RECEIPT, RECEIPT],
      }),
    ).toThrow("duplicate evidence receipt")

    const promoted = promote(ledger, request)
    expect(promote(promoted, request)).toEqual(promoted)
    expect(() =>
      promote(promoted, {
        ...request,
        evidenceReceiptIds: ["unissued-conflicting-receipt"],
      }),
    ).toThrow("support receipt is unissued")
  })

  it("rejects ledger entry lane-county mismatch", () => {
    expect(() =>
      SupportLedgerEntrySchema.parse({
        schemaVersion: "MunicipalitySupportLedgerEntryV1",
        county: "broward",
        municipalityLane: "miami",
        workflow: "opportunity-intake",
        factFamily: "property-identity",
        status: "unsupported",
        evidenceReceiptIds: [],
      }),
    ).toThrow()
  })
})
