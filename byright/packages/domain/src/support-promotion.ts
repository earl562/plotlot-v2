import {
  type IssuedSupportRegistry,
  verifyIssuedSupportReceipt,
} from "./issued-support-registry.js"
import {
  type SupportLedgerEntry,
  SupportLedgerEntrySchema,
  type SupportPromotionRequest,
} from "./support-ledger.js"

export function applySupportPromotion(
  ledger: readonly SupportLedgerEntry[],
  request: SupportPromotionRequest,
  context: {
    receiptRegistry: IssuedSupportRegistry
    evaluatedAt: Date
    enabledCounties?: readonly string[]
  },
): readonly SupportLedgerEntry[] {
  const coordinates = ledger.map((entry) =>
    [entry.county, entry.municipalityLane, entry.workflow, entry.factFamily].join(":"),
  )
  if (new Set(coordinates).size !== coordinates.length) {
    throw new Error("duplicate support coordinate")
  }
  if (new Set(request.evidenceReceiptIds).size !== request.evidenceReceiptIds.length) {
    throw new Error("duplicate evidence receipt")
  }
  if (!(context.enabledCounties ?? ["miami-dade"]).includes(request.county)) {
    throw new Error("county is not enabled for support promotion")
  }
  const failures = request.evidenceReceiptIds
    .map((receiptId) =>
      verifyIssuedSupportReceipt(
        context.receiptRegistry,
        {
          receiptId,
          county: request.county,
          municipalityLane: request.municipalityLane,
          workflow: request.workflow,
          factFamily: request.factFamily,
        },
        context.evaluatedAt,
      ),
    )
    .filter((failure) => failure !== undefined)
    .sort()
  if (failures[0] !== undefined) {
    throw new Error(`support receipt is ${failures[0]}`)
  }
  const matches = ledger.filter(
    (entry) =>
      entry.county === request.county &&
      entry.municipalityLane === request.municipalityLane &&
      entry.workflow === request.workflow &&
      entry.factFamily === request.factFamily,
  )
  const [current] = matches
  if (current === undefined || matches.length !== 1) {
    throw new Error("support coordinate is absent or duplicated")
  }
  if (current.status === "supported") {
    const identical =
      current.evidenceReceiptIds.length === request.evidenceReceiptIds.length &&
      current.evidenceReceiptIds.every(
        (receipt, index) => receipt === request.evidenceReceiptIds[index],
      )
    if (identical) {
      return ledger
    }
    throw new Error("conflicting promotion for supported coordinate")
  }
  return ledger.map((entry) => {
    const selected =
      entry.county === request.county &&
      entry.municipalityLane === request.municipalityLane &&
      entry.workflow === request.workflow &&
      entry.factFamily === request.factFamily
    return selected
      ? SupportLedgerEntrySchema.parse({
          ...entry,
          status: "supported",
          evidenceReceiptIds: request.evidenceReceiptIds,
        })
      : entry
  })
}
