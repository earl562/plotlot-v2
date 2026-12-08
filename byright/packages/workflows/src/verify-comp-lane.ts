import type { z } from "zod"
import {
  comparableEvent,
  compRange,
  decisionDigest,
  deedSchema,
  enumerationSchema,
  retrievalSchema,
  saleProductSchema,
  resolveCitation,
  rowDeedCrosswalkSchema,
  type CitationQuery,
  type CentsRange,
  type CompAuthority,
  type CompLane,
  type CompPacket,
  type CompScope,
  type MarketPolicy,
  type ProgramFacts,
  type SaleEvent,
} from "@byright/domain"

export type Reason =
  | "invalid-packet"
  | "review-required"
  | "subject-or-policy-unavailable"
  | "retrieval-incomplete"
  | "ineligible-selection"
  | "event-conflict"
  | "insufficient-events"
  | "unsupported-amount"
  | "program-not-by-right"
  | "costs-unavailable"
type Disposition = Readonly<{
  sourcePageRef: string
  pageRow: number
  decision: "included" | "excluded" | "duplicate" | "ineligible"
  reason: string
}>
export type LaneResult = Readonly<{
  retrievalRef: string
  events: readonly SaleEvent[]
  dispositions: readonly Disposition[]
  range: CentsRange | null
  blocker: Reason | null
}>
// The trusted adapter checks rights/tenant/grants, not just hash equality. Schema + rehash
// prevents record substitution or post-review mutation even on a faulty storage read.
export async function read<S extends z.ZodType>(args: {
  scope: CompScope
  authority: CompAuthority
  ref: string
  schema: S
}): Promise<z.output<S> | null> {
  const raw = await Promise.resolve()
    .then(() => args.authority.load(args.scope, args.ref))
    .catch(() => null)
  const parsed = args.schema.safeParse(raw)
  return parsed.success && (await decisionDigest(parsed.data)) === args.ref ? parsed.data : null
}
export function citationClosure(authority: CompAuthority, packet: CompPacket) {
  const resolved = new Map<string, string>()
  async function cite(
    recordSha256: string,
    purpose: CitationQuery["purpose"],
    sha256: string,
    effectiveOn = packet.asOf,
  ) {
    const query = { sha256, recordSha256, purpose, effectiveOn, asOf: packet.asOf }
    const receipt = await resolveCitation(authority, packet.scope, query)
    if (receipt)
      resolved.set(await decisionDigest(query), await decisionDigest({ ...query, ...receipt }))
    return receipt
  }
  return { cite, digest: () => decisionDigest([...resolved.values()].sort()) }
}
type Context = Readonly<{
  packet: CompPacket
  authority: CompAuthority
  program: ProgramFacts
  policy: MarketPolicy
  proof: ReturnType<typeof citationClosure>
}>
export async function verifyLane(lane: CompLane, context: Context): Promise<LaneResult> {
  const { packet, authority, program, policy, proof } = context
  const { scope } = packet,
    { retrievalRef, selections } = packet.lanes[lane]
  const retrieval = await read({ authority, scope, ref: retrievalRef, schema: retrievalSchema })
  const events: SaleEvent[] = [],
    dispositions: Disposition[] = []
  const finish = (blocker: Reason | null, range: CentsRange | null = null): LaneResult => ({
    retrievalRef,
    events,
    dispositions,
    blocker,
    range,
  })
  if (
    !retrieval ||
    retrieval.lane !== lane ||
    retrieval.subjectParcelId !== packet.subjectParcelId ||
    retrieval.marketPolicyRef !== packet.marketPolicyRef ||
    retrieval.asOf !== packet.asOf ||
    retrieval.marketArea !== program.marketArea ||
    retrieval.expectedRows !== selections.length ||
    retrieval.pages.reduce((n, p) => n + p.rows.length, 0) !== selections.length ||
    new Set(retrieval.pages.map((p) => p.sourceRef)).size !== retrieval.pages.length ||
    !retrieval.pages.every(
      (p, i) => p.continuation === (i === retrieval.pages.length - 1 ? "terminal" : "more"),
    )
  )
    return finish("retrieval-incomplete")
  const enumeration = await read({
    authority,
    scope,
    ref: retrieval.enumerationRef,
    schema: enumerationSchema,
  })
  if (
    !enumeration ||
    enumeration.lane !== lane ||
    enumeration.subjectParcelId !== packet.subjectParcelId ||
    enumeration.asOf !== packet.asOf ||
    enumeration.marketPolicyRef !== packet.marketPolicyRef ||
    enumeration.marketArea !== program.marketArea ||
    enumeration.totalRows !== retrieval.expectedRows ||
    enumeration.orderedPages.length !== retrieval.pages.length ||
    !retrieval.pages.every(
      (p, i) =>
        p.sourceRef === enumeration.orderedPages[i] && p.sourceRef !== enumeration.sourceIndexRef,
    )
  ) {
    return finish("retrieval-incomplete")
  }
  const indexSource = await proof.cite(
    retrieval.enumerationRef,
    "enumeration",
    enumeration.sourceIndexRef,
  )
  if (
    !indexSource ||
    !(
      await Promise.all(
        retrieval.pages.map((p) => proof.cite(retrievalRef, "retrieval-page", p.sourceRef)),
      )
    ).every((row) => row && row.provenanceRoot !== indexSource.provenanceRoot)
  )
    return finish("retrieval-incomplete")
  let index = 0,
    blocker: Reason | null = null
  for (const page of retrieval.pages) {
    for (const [pageRow, row] of page.rows.entries()) {
      const selection = selections[index++]
      if (!selection) return finish("retrieval-incomplete")
      const locator = { sourcePageRef: page.sourceRef, pageRow }
      if (selection.decision === "exclude") {
        dispositions.push({ ...locator, decision: "excluded", reason: selection.reason })
        continue
      }
      const [deed, product, link] = await Promise.all([
        read({ authority, scope, ref: selection.transactionRef, schema: deedSchema }),
        read({ authority, scope, ref: selection.productRef, schema: saleProductSchema }),
        read({ authority, scope, ref: selection.crosswalkRef, schema: rowDeedCrosswalkSchema }),
      ])
      if (
        !deed ||
        !product ||
        !link ||
        link.resolution !== "unique-recording-reference" ||
        link.retrievalRef !== retrievalRef ||
        link.pageRow !== pageRow ||
        link.sourcePageRef !== page.sourceRef ||
        link.transactionRef !== selection.transactionRef ||
        !(await proof.cite(
          selection.crosswalkRef,
          "row-deed-crosswalk",
          link.linkSourceRef,
          deed.saleDate,
        )) ||
        !comparableEvent({ row, deed, product, lane, asOf: packet.asOf, program, policy })
      ) {
        blocker = "ineligible-selection"
        dispositions.push({ ...locator, decision: "ineligible", reason: blocker })
        continue
      }
      const [recording, qualification, atSale] = await Promise.all([
        proof.cite(selection.transactionRef, "recording", deed.recordingRef, deed.saleDate),
        proof.cite(
          selection.transactionRef,
          "sale-qualification",
          deed.qualificationRef,
          deed.saleDate,
        ),
        proof.cite(selection.productRef, "sale-product", product.productSourceRef, deed.saleDate),
      ])
      if (
        !recording ||
        !qualification ||
        !atSale ||
        atSale.provenanceRoot === recording.provenanceRoot ||
        atSale.provenanceRoot === qualification.provenanceRoot
      ) {
        blocker = "ineligible-selection"
        dispositions.push({ ...locator, decision: "ineligible", reason: blocker })
        continue
      }
      const prior = events.find(
        (e) => e.eventId === deed.eventId || e.parcelId === product.parcelId,
      )
      if (prior) {
        if (
          prior.transactionRef === selection.transactionRef &&
          prior.productRef === selection.productRef
        ) {
          dispositions.push({ ...locator, decision: "duplicate", reason: "same-evidence" })
          continue
        }
        blocker = "event-conflict"
        dispositions.push({ ...locator, decision: "ineligible", reason: blocker })
        continue
      }
      events.push({
        ...locator,
        eventId: deed.eventId,
        parcelId: product.parcelId,
        saleDate: deed.saleDate,
        priceCents: deed.considerationCents,
        areaSqft: lane === "land" ? product.lotSqft : product.finishedSqft,
        transactionRef: selection.transactionRef,
        productRef: selection.productRef,
      })
      dispositions.push({ ...locator, decision: "included", reason: selection.reason })
    }
  }
  if (blocker) return finish(blocker)
  if (events.length < policy.minimumPerLane) return finish("insufficient-events")
  const range = compRange(events, lane === "land" ? program.lotSqft : null)
  return range ? finish(null, range) : finish("unsupported-amount")
}
