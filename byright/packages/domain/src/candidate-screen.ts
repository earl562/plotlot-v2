import { z } from "zod"

// Storage format v1: all strings in the payload are finite vocabularies, never free text.
const orderedStages = [
  "identity",
  "localTruth",
  "legalCapacity",
  "developmentPrograms",
  "marketEvidence",
] as const
const stage = z.enum(orderedStages)
const stageStatus = z.enum(["not-started", "completed", "blocked"])
export const candidateScreenLaneLimit = 10
const count = z.int().min(0).max(candidateScreenLaneLimit)
export const candidateScreenV1 = z
  .strictObject({
    executionScope: z.literal("candidate-screen-only"),
    legalCapacityStatus: z.literal("not-adjudicated"),
    trace: z.array(stage).max(5).readonly(),
    stages: z
      .strictObject({
        identity: stageStatus,
        localTruth: stageStatus,
        legalCapacity: stageStatus,
        developmentPrograms: stageStatus,
        marketEvidence: stageStatus,
        underwriting: z.literal("not-started"),
        review: z.literal("not-started"),
      })
      .readonly(),
    code: z.enum([
      "command-invalid",
      "unsupported-scope",
      "run-window-invalid",
      "identity-conflict",
      "identity-unavailable",
      "identity-ambiguous",
      "local-truth-unavailable",
      "legal-capacity-unavailable",
      "program-ineligible",
      "sales-subject-ambiguous",
      "sales-subject-conflict",
      "sales-unavailable",
      "candidate-review-required",
      "requested-scope-complete",
    ]),
    candidateCounts: z.strictObject({ land: count, "finished-sale": count }).readonly(),
    salesAttempts: z
      .array(
        z
          .strictObject({
            lane: z.enum(["land", "finished-sale"]),
            operation: z.enum(["subject", "neighborhood"]),
            status: z.enum(["received", "rejected"]),
          })
          .readonly(),
      )
      .max(4)
      .readonly(),
    verifiedCompCount: z.literal(0),
    pricingStatus: z.literal("unpriced"),
    decision: z.literal("review"),
    releaseStatus: z.literal("blocked"),
  })
  .refine((screen) => {
    const { trace, stages, code, salesAttempts, candidateCounts } = screen
    const expectedLength = {
      "command-invalid": 0,
      "unsupported-scope": 0,
      "run-window-invalid": 0,
      "identity-conflict": 1,
      "identity-unavailable": 1,
      "identity-ambiguous": 1,
      "local-truth-unavailable": 2,
      "legal-capacity-unavailable": 3,
      "program-ineligible": 4,
      "sales-subject-ambiguous": 5,
      "sales-subject-conflict": 5,
      "sales-unavailable": 5,
      "candidate-review-required": 5,
      "requested-scope-complete": trace.length,
    }[code]
    if (
      expectedLength !== trace.length ||
      (code === "requested-scope-complete" && (trace.length < 1 || trace.length > 3))
    )
      return false
    const completed = code === "requested-scope-complete" || code === "candidate-review-required"
    if (
      !orderedStages.every((name, i) =>
        i >= trace.length
          ? stages[name] === "not-started"
          : trace[i] === name &&
            stages[name] === (i === trace.length - 1 && !completed ? "blocked" : "completed"),
      )
    )
      return false
    if (trace.length < 5)
      return (
        salesAttempts.length === 0 &&
        candidateCounts.land === 0 &&
        candidateCounts["finished-sale"] === 0
      )
    if (
      !salesAttempts.every(
        (attempt, i) =>
          attempt.lane === (i < 2 ? "land" : "finished-sale") &&
          attempt.operation === (i % 2 === 0 ? "subject" : "neighborhood") &&
          (attempt.status === "received" || i === salesAttempts.length - 1),
      )
    )
      return false
    if (candidateCounts.land > 0 !== salesAttempts.length >= 3) return false
    if (candidateCounts["finished-sale"] > 0 !== completed) return false
    if (code === "sales-subject-ambiguous" || code === "sales-subject-conflict") {
      const last = salesAttempts.at(-1)
      return last?.operation === "subject" && last.status === "received"
    }
    return !completed || (salesAttempts.length === 4 && salesAttempts[3]?.status === "received")
  }, "Inconsistent candidate-screen trace")
  .readonly()

export type CandidateScreenV1 = z.infer<typeof candidateScreenV1>
