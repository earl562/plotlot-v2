import {
  batchReviewSchema,
  citationQuerySchema,
  citationReceiptSchema,
  compPacketSchema,
  decisionDigest,
} from "@byright/domain"
import { z } from "zod"
import { evaluateDealDecision, prepareDealReview } from "./deal-decision.js"

const hash = z.string().regex(/^[0-9a-f]{64}$/)
const scopeSchema = compPacketSchema.unwrap().shape.scope
export const dealInvocationVersion = "ByRightDealDecisionV1"
const envelope = z.strictObject({
  version: z.literal(dealInvocationVersion),
  op: z.enum(["prepare", "evaluate"]),
  scope: scopeSchema,
  packet: compPacketSchema,
  records: z
    .array(z.strictObject({ sha256: hash, payload: z.record(z.string(), z.json()) }))
    .max(128),
  citations: z.array(citationReceiptSchema).max(256),
  review: batchReviewSchema.nullable(),
})

export async function invokeDealDecision(raw: unknown) {
  const invalid = { ok: false, code: "invalid-input" } as const
  const parsed = envelope.safeParse(raw)
  if (!parsed.success) return invalid
  const { op, scope, packet, records, citations, review } = parsed.data
  const scopeHash = await decisionDigest(scope)
  if (
    scopeHash !== (await decisionDigest(packet.scope)) ||
    (op === "prepare") !== (review === null) ||
    (review &&
      ((await decisionDigest(review.scope)) !== scopeHash ||
        review.packetSha256 !== (await decisionDigest(packet))))
  )
    return invalid
  const documents = new Map<string, unknown>()
  for (const { sha256, payload } of records) {
    if (documents.has(sha256) || (await decisionDigest(payload)) !== sha256) return invalid
    documents.set(sha256, payload)
  }
  const proofs = new Map<string, unknown>()
  for (const receipt of citations) {
    const { scope: bound, rightsRef: _rights, provenanceRoot: _root, ...query } = receipt
    if ((await decisionDigest(bound)) !== scopeHash || !documents.has(query.recordSha256))
      return invalid
    const key = await decisionDigest(citationQuerySchema.parse(query))
    if (proofs.has(key)) return invalid
    proofs.set(key, receipt)
  }
  const authority: import("@byright/domain").CompAuthority = {
    load: async (bound, digest) =>
      (await decisionDigest(bound)) === scopeHash ? documents.get(digest) : null,
    cite: async (bound, query) =>
      (await decisionDigest(bound)) === scopeHash ? proofs.get(await decisionDigest(query)) : null,
    review: async (bound, digest) =>
      (await decisionDigest(bound)) === scopeHash && review?.packetSha256 === digest
        ? review
        : null,
  }
  const output =
    op === "prepare"
      ? await prepareDealReview(packet, authority)
      : await evaluateDealDecision(packet, authority)
  return { ok: true, op, output, outputSha256: await decisionDigest(output) } as const
}
