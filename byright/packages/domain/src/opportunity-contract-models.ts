import { z } from "zod"

export {
  type OpportunityDecisionProjection,
  OpportunityDecisionProjectionSchema,
} from "./opportunity-projection-model.js"

import { countyForLane } from "./support-coordinate.js"
import { SupportReadinessInputSchema } from "./support-readiness-models.js"

const CountySchema = z.enum(["miami-dade", "broward", "palm-beach"])

const BuyerPersonaInputSchema = z
  .object({
    buyerKind: z.enum(["general-contractor-developer", "private-investor", "land-developer"]),
    role: z.enum(["acquisition-lead", "preconstruction-lead"]),
    decisionIntent: z.enum(["pursue", "control"]),
    targetStrategy: z.enum([
      "build-to-sell",
      "build-to-rent",
      "renovate",
      "teardown",
      "subdivision",
      "hold",
    ]),
  })
  .strict()

const OpportunityInputSchema = z
  .object({
    externalId: z.string().min(1),
    address: z.string().min(1),
    county: CountySchema,
    municipalityLane: z.enum([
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
    developmentProgramId: z.string().min(1),
  })
  .strict()
  .superRefine((value, context) => {
    if (countyForLane(value.municipalityLane) !== value.county) {
      context.addIssue({ code: "custom", message: "municipality lane does not belong to county" })
    }
  })

const VerifiedFactInputSchema = z
  .object({
    status: z.enum(["verified", "ambiguous", "stale", "conflict"]),
    evidenceReceiptIds: z.array(z.string().min(1)),
  })
  .strict()
  .superRefine((value, context) => {
    if (value.status === "verified" && value.evidenceReceiptIds.length === 0) {
      context.addIssue({
        code: "custom",
        message: "verified facts require evidence receipts",
        path: ["evidenceReceiptIds"],
      })
    }
  })

const MarketEvidenceInputSchema = z
  .object({
    status: z.enum(["verified", "thin", "stale", "conflict"]),
    evidenceReceiptIds: z.array(z.string().min(1)),
  })
  .strict()
  .superRefine((value, context) => {
    if (value.status === "verified" && value.evidenceReceiptIds.length === 0) {
      context.addIssue({
        code: "custom",
        message: "verified market evidence requires receipts",
        path: ["evidenceReceiptIds"],
      })
    }
  })

const ReviewInputSchema = z
  .object({
    status: z.enum(["pending", "approved"]),
    analystId: z.string().min(1),
    reviewerId: z.string().min(1).nullable().optional(),
  })
  .strict()
  .superRefine((value, context) => {
    if (
      value.status === "approved" &&
      (value.reviewerId === undefined ||
        value.reviewerId === null ||
        value.reviewerId === value.analystId)
    ) {
      context.addIssue({
        code: "custom",
        message: "approval requires a distinct reviewer",
        path: ["reviewerId"],
      })
    }
  })

export const OpportunityDecisionInputSchema = z
  .object({
    schemaVersion: z.literal("OpportunityDecisionInputV1"),
    persona: BuyerPersonaInputSchema,
    opportunity: OpportunityInputSchema,
    facts: z
      .object({
        propertyIdentity: VerifiedFactInputSchema,
        localTruth: VerifiedFactInputSchema,
        constraintsCapacity: VerifiedFactInputSchema,
        marketEvidence: MarketEvidenceInputSchema,
        underwriting: VerifiedFactInputSchema,
      })
      .strict(),
    support: SupportReadinessInputSchema,
    proposedCeilingCents: z.number().int().positive(),
    review: ReviewInputSchema,
    requestedRelease: z.boolean(),
    externalAction: z.literal("none"),
  })
  .strict()
  .superRefine((value, context) => {
    if (
      value.support.county !== value.opportunity.county ||
      value.support.municipalityLane !== value.opportunity.municipalityLane
    ) {
      context.addIssue({
        code: "custom",
        message: "support receipts must match the opportunity coordinate",
        path: ["support"],
      })
    }
  })

export type OpportunityDecisionInput = z.infer<typeof OpportunityDecisionInputSchema>
