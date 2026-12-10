import {
  batchReviewSchema,
  compLanes,
  compPacketSchema,
  compPolicySchema,
  compProgramSchema,
  decisionDigest,
  fixedAcquisitionRange,
  fixedCostsSchema,
  economicBasisKeys,
  type ReviewClosures,
  type CompAuthority,
  type CompLane,
} from "@byright/domain"
import {
  read,
  citationClosure,
  verifyLane,
  type Reason,
  type LaneResult,
} from "./verify-comp-lane.js"

type Lanes = Readonly<Record<CompLane, LaneResult | null>>
type Result = Readonly<{
  version: "internal-single-home-decision.v1"
  packetSha256: string | null
  approvalId: string | null
  principalId: string | null
  releaseStatus: "blocked"
  recommendedOffer: null
  lanes: Lanes
  economics: ReturnType<typeof fixedAcquisitionRange> | null
  blockers: readonly string[]
  closures: ReviewClosures | null
}>
function empty(blocker: Reason, packetSha256: string | null = null): Result {
  return {
    version: "internal-single-home-decision.v1",
    releaseStatus: "blocked",
    recommendedOffer: null,
    packetSha256,
    approvalId: null,
    principalId: null,
    lanes: { land: null, "finished-sale": null },
    economics: null,
    blockers: [blocker],
    closures: null,
  }
}
const active = (record: { effectiveFrom: string; expiresOn: string }, asOf: string) =>
  record.effectiveFrom <= asOf && asOf <= record.expiresOn

// Internal assessment only. Neither the review-preparation projection nor the unapproved result exports private price.
async function inspect(proposal: unknown, authority: CompAuthority): Promise<Result> {
  const parsed = compPacketSchema.safeParse(proposal)
  if (!parsed.success) return empty("invalid-packet")
  const packet = parsed.data,
    { scope } = packet,
    packetSha256 = await decisionDigest(packet)
  const [program, policy] = await Promise.all([
    read({ scope, authority, ref: packet.programRef, schema: compProgramSchema }),
    read({ scope, authority, ref: packet.marketPolicyRef, schema: compPolicySchema }),
  ])
  if (
    !program ||
    !policy ||
    program.subjectParcelId !== packet.subjectParcelId ||
    !active(program, packet.asOf) ||
    !active(policy, packet.asOf)
  ) {
    return empty("subject-or-policy-unavailable", packetSha256)
  }
  const proof = citationClosure(authority, packet)
  if (
    !(
      await Promise.all([
        proof.cite(packet.programRef, "identity", program.identityRef),
        proof.cite(packet.programRef, "jurisdiction", program.jurisdictionRef),
        proof.cite(packet.marketPolicyRef, "market-policy", policy.policyBasis),
      ])
    ).every(Boolean)
  )
    return empty("subject-or-policy-unavailable", packetSha256)
  const context = { packet, program, policy, authority }
  const landProof = citationClosure(authority, packet),
    finishedProof = citationClosure(authority, packet)
  const yieldProof = citationClosure(authority, packet),
    costProof = citationClosure(authority, packet)
  const [land, finished] = await Promise.all([
    verifyLane("land", { ...context, proof: landProof }),
    verifyLane("finished-sale", { ...context, proof: finishedProof }),
  ])
  const overlap = land.events.some((a) =>
    finished.events.some((b) => a.eventId === b.eventId || a.parcelId === b.parcelId),
  )
  const lanes = {
    land: overlap ? { ...land, range: null, blocker: "event-conflict" as const } : land,
    "finished-sale": overlap
      ? { ...finished, range: null, blocker: "event-conflict" as const }
      : finished,
  }
  const blockers: string[] = compLanes.flatMap((lane) =>
    lanes[lane].blocker ? [`${lane}:${lanes[lane].blocker}`] : [],
  )
  if (
    program.legalBasis !== "by-right" ||
    program.units !== 1 ||
    !(await yieldProof.cite(packet.programRef, "yield", program.yieldRef))
  )
    blockers.push("program-not-by-right")
  const costs = packet.costProfileRef
    ? await read({ scope, authority, ref: packet.costProfileRef, schema: fixedCostsSchema })
    : null
  const costRef = packet.costProfileRef
  if (
    !costs ||
    !costRef ||
    costs.programRef !== packet.programRef ||
    !active(costs, packet.asOf) ||
    !(
      await Promise.all(economicBasisKeys.map((k) => costProof.cite(costRef, k, costs[k].basisRef)))
    ).every(Boolean)
  )
    blockers.push("costs-unavailable")
  const closures = {
    subject: await proof.digest(),
    land: await landProof.digest(),
    "finished-sale": await finishedProof.digest(),
    yield: await yieldProof.digest(),
    costs: await costProof.digest(),
  }
  return {
    version: "internal-single-home-decision.v1",
    packetSha256,
    approvalId: null,
    principalId: null,
    releaseStatus: "blocked",
    recommendedOffer: null,
    lanes,
    closures,
    economics:
      !blockers.length && costs && finished.range
        ? fixedAcquisitionRange(finished.range, costs)
        : null,
    blockers,
  }
}

/** Server-internal review coordinate. Never gives a price or a claim that an event is approved. */
export async function prepareDealReview(proposal: unknown, authority: CompAuthority) {
  const { packetSha256, closures, blockers } = await inspect(proposal, authority)
  return { packetSha256, closures, blockers } as const
}

export async function evaluateDealDecision(
  proposal: unknown,
  authority: CompAuthority,
): Promise<Result> {
  const parsed = compPacketSchema.safeParse(proposal)
  if (!parsed.success) return empty("invalid-packet")
  const packet = parsed.data,
    { scope } = packet,
    digest = await decisionDigest(packet)
  const review = batchReviewSchema.safeParse(
    await Promise.resolve()
      .then(() => authority.review(scope, digest))
      .catch(() => null),
  )
  if (
    !review.success ||
    review.data.packetSha256 !== digest ||
    (await decisionDigest(review.data.scope)) !== (await decisionDigest(scope))
  )
    return empty("review-required", digest)
  const assessment = await inspect(packet, authority)
  if (!assessment.closures) return assessment
  const current = assessment.closures,
    expected = review.data.closures
  if (current.subject !== expected.subject) return empty("review-required", digest)
  const stale = (["land", "finished-sale", "yield", "costs"] as const).filter(
    (k) => current[k] !== expected[k],
  )
  return {
    ...assessment,
    approvalId: review.data.approvalId,
    principalId: review.data.principalId,
    lanes: {
      land: stale.includes("land") ? null : assessment.lanes.land,
      "finished-sale": stale.includes("finished-sale") ? null : assessment.lanes["finished-sale"],
    },
    economics: stale.length ? null : assessment.economics,
    blockers: [...assessment.blockers, ...stale.map((k) => "review-stale:" + k)],
  }
}
