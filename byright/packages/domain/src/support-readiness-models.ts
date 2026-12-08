import { z } from "zod"
import { countyForLane } from "./support-coordinate.js"
import { MUNICIPALITY_LANES, WORKFLOW_FACT_FAMILIES } from "./support-ledger.js"

const CoordinateReceiptInputSchema = z
  .object({
    workflow: z.enum(WORKFLOW_FACT_FAMILIES.map((entry) => entry.workflow)),
    factFamily: z.enum(WORKFLOW_FACT_FAMILIES.flatMap((entry) => entry.factFamilies)),
    evidenceReceiptId: z.string().min(1),
  })
  .strict()

export const SupportReadinessInputSchema = z
  .object({
    county: z.enum(["miami-dade", "broward", "palm-beach"]),
    municipalityLane: z.enum(MUNICIPALITY_LANES.map((lane) => lane.municipalityLane)),
    coordinateReceipts: z.array(CoordinateReceiptInputSchema),
  })
  .strict()
  .superRefine((value, context) => {
    if (countyForLane(value.municipalityLane) !== value.county) {
      context.addIssue({ code: "custom", message: "municipality lane does not belong to county" })
    }
    const coordinates = value.coordinateReceipts.map(({ workflow, factFamily }) =>
      [workflow, factFamily].join(":"),
    )
    const receiptIds = value.coordinateReceipts.map(({ evidenceReceiptId }) => evidenceReceiptId)
    if (new Set(coordinates).size !== coordinates.length) {
      context.addIssue({ code: "custom", message: "support coordinates must be unique" })
    }
    if (new Set(receiptIds).size !== receiptIds.length) {
      context.addIssue({ code: "custom", message: "evidence receipt IDs must be unique" })
    }
    for (const receipt of value.coordinateReceipts) {
      const definition = WORKFLOW_FACT_FAMILIES.find(
        (candidate) => candidate.workflow === receipt.workflow,
      )
      if (!definition?.factFamilies.some((factFamily) => factFamily === receipt.factFamily)) {
        context.addIssue({ code: "custom", message: "fact family does not belong to workflow" })
      }
    }
  })
