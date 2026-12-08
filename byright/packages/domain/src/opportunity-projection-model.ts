import { z } from "zod"
import { assertNever } from "./errors.js"

export const OpportunityDecisionProjectionSchema = z
  .object({
    schemaVersion: z.literal("OpportunityDecisionProjectionV1"),
    processing: z.enum(["not-started", "running", "complete", "blocked"]),
    readiness: z.enum(["blocked", "provisional", "ready"]),
    pricing: z.enum(["unpriced", "provisional", "evidence-supported"]),
    review: z.enum(["unreviewed", "review-required", "approved"]),
    release: z.enum(["blocked", "eligible", "released"]),
    status: z.enum(["blocked", "provisional", "released"]),
    recommendation: z.enum(["abstain", "pursue", "control", "pass"]),
    verifiedCeilingCents: z.number().int().positive().nullable(),
    evidenceReceiptIds: z.array(z.string().min(1)),
    blockerCodes: z.array(z.string().min(1)),
  })
  .strict()
  .superRefine((value, context) => {
    let valid: boolean
    switch (value.status) {
      case "blocked":
        valid =
          value.processing === "blocked" &&
          value.readiness === "blocked" &&
          value.pricing === "unpriced" &&
          value.release === "blocked" &&
          value.recommendation === "abstain" &&
          value.verifiedCeilingCents === null &&
          value.blockerCodes.length > 0
        break
      case "provisional": {
        const incomplete =
          value.processing === "complete" &&
          value.readiness === "provisional" &&
          value.pricing === "unpriced" &&
          value.release === "blocked" &&
          value.recommendation === "abstain" &&
          value.verifiedCeilingCents === null &&
          value.blockerCodes.length > 0
        const eligible =
          value.processing === "complete" &&
          value.readiness === "ready" &&
          value.pricing === "evidence-supported" &&
          value.review === "approved" &&
          value.release === "eligible" &&
          (value.recommendation === "pursue" || value.recommendation === "control") &&
          value.verifiedCeilingCents !== null &&
          value.evidenceReceiptIds.length > 0 &&
          value.blockerCodes.length === 0
        valid = incomplete || eligible
        break
      }
      case "released":
        valid =
          value.processing === "complete" &&
          value.readiness === "ready" &&
          value.pricing === "evidence-supported" &&
          value.review === "approved" &&
          value.release === "released" &&
          (value.recommendation === "pursue" || value.recommendation === "control") &&
          value.verifiedCeilingCents !== null &&
          value.evidenceReceiptIds.length > 0 &&
          value.blockerCodes.length === 0
        break
      default:
        return assertNever(value.status)
    }
    if (!valid) {
      context.addIssue({
        code: "custom",
        message: "aggregate status exceeds its evidence dimensions",
      })
    }
  })

export type OpportunityDecisionProjection = z.infer<typeof OpportunityDecisionProjectionSchema>
