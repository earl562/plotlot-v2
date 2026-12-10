import { describe, expect, it } from "vitest"
import type { IssuedSupportRegistry } from "../src/index.js"
import {
  evaluateOpportunityDecision,
  issuedSupportRegistryAuditSha256,
  parseIssuedSupportRegistry,
  parseOpportunityDecisionInput,
  verifyIssuedSupportReceipt,
} from "../src/index.js"
import { decisionPayload, issuedRegistryPayload } from "./opportunity-contract-test-support.js"

const EVALUATED_AT = new Date("2026-07-25T00:00:00Z")

describe("issued support receipt registry", () => {
  it("binds the complete canonical registry to the cross-runtime audit digest", async () => {
    const registry = issuedRegistryPayload()

    expect(await issuedSupportRegistryAuditSha256(registry)).toBe(registry.auditSha256)
  })

  it("blocks a coordinate-shaped but unissued 64-f forgery", () => {
    const payload = decisionPayload()
    for (const receipt of payload.support.coordinateReceipts) {
      receipt.evidenceReceiptId = `support:miami-dade:miami:${receipt.workflow}:${receipt.factFamily}:${"f".repeat(64)}`
    }
    const result = evaluateOpportunityDecision(parseOpportunityDecisionInput(payload), {
      receiptRegistry: parseIssuedSupportRegistry(issuedRegistryPayload()),
      evaluatedAt: EVALUATED_AT,
    })

    expect(result.status).toBe("blocked")
    expect(result.recommendation).toBe("abstain")
    expect(result.verifiedCeilingCents).toBeNull()
    expect(result.blockerCodes).toEqual(["support-receipt-unissued"])
  })

  it.each([
    ["revoked", EVALUATED_AT, "support-receipt-revoked"],
    ["expired", new Date("2027-07-02T00:00:00Z"), "support-receipt-expired"],
    ["future", new Date("2026-06-30T00:00:00Z"), "support-receipt-not-yet-issued"],
  ])("blocks inactive issued receipts", (state, evaluatedAt, expected) => {
    const registryPayload = issuedRegistryPayload()
    if (state === "revoked") {
      registryPayload.registryId = "plotlot-public-test-registry-revoked-2026-07-24"
      registryPayload.auditSha256 =
        "251c8b36f80a7d2ca792868900a75c8589334914a4257f36c69a392f1f271098"
      registryPayload.receipts[0].revokedAt = "2026-07-24T00:00:00Z"
    }
    const result = evaluateOpportunityDecision(parseOpportunityDecisionInput(decisionPayload()), {
      receiptRegistry: parseIssuedSupportRegistry(registryPayload),
      evaluatedAt,
    })

    expect(result.status).toBe("blocked")
    expect(result.blockerCodes).toEqual([expected])
  })

  it("blocks receipts rebound to another coordinate", () => {
    const payload = decisionPayload()
    payload.support.coordinateReceipts[0].evidenceReceiptId =
      payload.support.coordinateReceipts[1].evidenceReceiptId
    payload.support.coordinateReceipts[1].evidenceReceiptId = "unissued-replacement"
    const result = evaluateOpportunityDecision(parseOpportunityDecisionInput(payload), {
      receiptRegistry: parseIssuedSupportRegistry(issuedRegistryPayload()),
      evaluatedAt: EVALUATED_AT,
    })

    expect(result.status).toBe("blocked")
    expect(new Set(result.blockerCodes)).toEqual(
      new Set(["support-receipt-rebound", "support-receipt-unissued"]),
    )
  })

  it.each([
    "issuerId",
    "keyVersion",
    "schemaVersion",
  ])("rejects unknown registry authority or version: %s", (field) => {
    const payload = issuedRegistryPayload()
    if (field === "schemaVersion") payload.schemaVersion = "IssuedSupportRegistryV999"
    else payload.receipts[0][field] = "unknown"

    expect(() => parseIssuedSupportRegistry(payload)).toThrow()
  })

  it.each(["receiptId", "coordinate"])("rejects duplicate registry entries: %s", (field) => {
    const payload = issuedRegistryPayload()
    const duplicate = { ...payload.receipts[0] }
    if (field === "coordinate") duplicate.receiptId = "different-issued-id"
    payload.receipts.push(duplicate)

    expect(() => parseIssuedSupportRegistry(payload)).toThrow()
  })

  it("deeply freezes every post-parse trust field", () => {
    const registry = parseIssuedSupportRegistry(issuedRegistryPayload())
    const mutableRegistry = registry as unknown as Record<string, unknown>
    const receipt = registry.receipts[0] as unknown as Record<string, unknown>
    const mutations = [
      () => {
        mutableRegistry.schemaVersion = "IssuedSupportRegistryV999"
      },
      () => {
        mutableRegistry.registryId = "attacker-registry"
      },
      () => {
        mutableRegistry.auditSha256 = "f".repeat(64)
      },
      () => {
        receipt.receiptId = "opportunity-chosen-receipt"
      },
      () => {
        receipt.municipalityLane = "unincorporated-miami-dade"
      },
      () => {
        receipt.workflow = "decision-release"
      },
      () => {
        receipt.factFamily = "reviewer-approval"
      },
      () => {
        receipt.sourceId = "attacker-source"
      },
      () => {
        receipt.evidenceSha256 = "f".repeat(64)
      },
      () => {
        receipt.issuerId = "attacker"
      },
      () => {
        receipt.keyVersion = "attacker-v1"
      },
      () => {
        receipt.issuedAt = "2000-01-01T00:00:00Z"
      },
      () => {
        receipt.expiresAt = "2999-01-01T00:00:00Z"
      },
      () => {
        receipt.revokedAt = null
      },
      () => {
        receipt.schemaVersion = "IssuedSupportReceiptV999"
      },
    ]

    for (const mutate of mutations) expect(mutate).toThrow(TypeError)
  })

  it("freezes receipt insertion, removal, and reorder after parsing", () => {
    const registry = parseIssuedSupportRegistry(issuedRegistryPayload())
    const receipts = registry.receipts as unknown as unknown[]

    expect(() => receipts.push({})).toThrow(TypeError)
    expect(() => receipts.pop()).toThrow(TypeError)
    expect(() => receipts.splice(0, 1)).toThrow(TypeError)
    expect(() => receipts.reverse()).toThrow(TypeError)
    expect(registry.receipts).toHaveLength(10)
  })

  it("blocks the exact post-parse receipt-ID mutation release attack", () => {
    const payload = decisionPayload()
    for (const receipt of payload.support.coordinateReceipts) {
      receipt.evidenceReceiptId = `support:miami-dade:miami:${receipt.workflow}:${receipt.factFamily}:${"f".repeat(64)}`
    }
    const registry = parseIssuedSupportRegistry(issuedRegistryPayload())
    const mutateRegistryToMatchOpportunity = () => {
      for (const [index, receipt] of payload.support.coordinateReceipts.entries()) {
        const issued = registry.receipts[index] as unknown as Record<string, unknown>
        issued.receiptId = receipt.evidenceReceiptId
      }
    }

    expect(mutateRegistryToMatchOpportunity).toThrow(TypeError)
    const result = evaluateOpportunityDecision(parseOpportunityDecisionInput(payload), {
      receiptRegistry: registry,
      evaluatedAt: EVALUATED_AT,
    })
    expect(result.status).toBe("blocked")
    expect(result.verifiedCeilingCents).toBeNull()
    expect(result.blockerCodes).toEqual(["support-receipt-unissued"])
  })

  it.each([
    ["plain structural payload", () => issuedRegistryPayload()],
    ["spread clone", () => ({ ...parseIssuedSupportRegistry(issuedRegistryPayload()) })],
    [
      "structured clone",
      () => structuredClone(parseIssuedSupportRegistry(issuedRegistryPayload())),
    ],
    [
      "JSON reparse",
      () => JSON.parse(JSON.stringify(parseIssuedSupportRegistry(issuedRegistryPayload()))),
    ],
    [
      "prototype-derived object",
      () => Object.create(parseIssuedSupportRegistry(issuedRegistryPayload())),
    ],
  ])("blocks an unverified %s registry", (_name, makeRegistry) => {
    const registry = makeRegistry() as IssuedSupportRegistry
    const result = evaluateOpportunityDecision(parseOpportunityDecisionInput(decisionPayload()), {
      receiptRegistry: registry,
      evaluatedAt: EVALUATED_AT,
    })

    expect(result.status).toBe("blocked")
    expect(result.recommendation).toBe("abstain")
    expect(result.verifiedCeilingCents).toBeNull()
    expect(result.blockerCodes).toEqual(["support-registry-unverified"])
    expect(
      verifyIssuedSupportReceipt(
        registry,
        {
          receiptId: issuedRegistryPayload().receipts[0].receiptId,
          county: "miami-dade",
          municipalityLane: "miami",
          workflow: "property-identity",
          factFamily: "parcel-identity",
        },
        EVALUATED_AT,
      ),
    ).toBe("registry-unverified")
  })

  it("rejects content relabeling with a copied audit digest", () => {
    const registry = issuedRegistryPayload()
    registry.receipts[0].receiptId = "opportunity-selected-forged-receipt"

    expect(() => parseIssuedSupportRegistry(registry)).toThrow(
      "registry content does not match its pinned audit digest",
    )
  })
})
