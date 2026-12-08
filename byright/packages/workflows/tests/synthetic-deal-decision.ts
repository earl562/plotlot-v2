import { createHash } from "node:crypto"
import type { CitationQuery } from "@byright/domain"
import { createPalmBeachPropertySalesResult } from "@byright/data"

// Independent test encoder; no application hash/quantile/finance helper derives an expectation.
export function digest(value: unknown): string {
  const sorted = (v: unknown): unknown =>
    Array.isArray(v)
      ? v.map(sorted)
      : v && typeof v === "object"
        ? Object.fromEntries(
            Object.entries(v)
              .sort(([a], [b]) => (a < b ? -1 : a > b ? 1 : 0))
              .map(([k, x]) => [k, sorted(x)]),
          )
        : v
  return createHash("sha256")
    .update(JSON.stringify(sorted(value)))
    .digest("hex")
}
const scope = {
  tenantId: "tenant_1",
  workspaceId: "workspace_1",
  analysisId: "analysis_1",
  runId: "engrun_1",
  parentSha256: "1".repeat(64),
}
const subjectParcelId = "9".repeat(17),
  asOf = "2026-06-01",
  basis = "e".repeat(64)
const dates = { effectiveFrom: "2026-01-01", expiresOn: "2026-12-31" }
export type Variant =
  | "valid"
  | "duplicate"
  | "wrong-product"
  | "missing-cost"
  | "partial"
  | "no-bid"
  | "cost-bump"
  | "no-review"
  | "changed"
  | "different-subject"
  | "discretionary"
  | "repeat-row"
  | "short-enumeration"
  | "missing-deed"
  | "multi-parcel"
  | "stale"
  | "future"
  | "wrong-market"
  | "alias"
  | "wrong-hash"
  | "higher-minimum"
  | "mis-scoped"
  | "stale-policy"
  | "exclusion"
  | "no-jurisdiction-proof"
  | "no-yield-proof"
  | "no-finance-proof"
  | "same-provenance"
  | "citation-transplant"
  | "correlated-index"
  | "unlinked-row"
export function syntheticDealScenario(variant: Variant) {
  const records = new Map<string, unknown>()
  const put = (v: unknown) => {
    const ref = digest(v)
    records.set(ref, v)
    return ref
  }
  const citations = new Map<
    string,
    CitationQuery & { scope: typeof scope; rightsRef: string; provenanceRoot: string }
  >()
  const attest = (
    recordSha256: string,
    purpose: CitationQuery["purpose"],
    sha256: string,
    effectiveOn = asOf,
  ) => {
    const query = { recordSha256, purpose, sha256, effectiveOn, asOf }
    const receipt = { ...query, scope, rightsRef: "a".repeat(64), provenanceRoot: sha256 }
    if (
      (variant === "no-jurisdiction-proof" && purpose === "jurisdiction") ||
      (variant === "no-yield-proof" && purpose === "yield") ||
      (variant === "no-finance-proof" && purpose === "financing")
    )
      return
    if (variant === "citation-transplant") receipt.recordSha256 = "f".repeat(64)
    if (
      (variant === "same-provenance" &&
        ["recording", "sale-qualification", "sale-product"].includes(purpose)) ||
      (variant === "correlated-index" && ["retrieval-page", "enumeration"].includes(purpose))
    )
      receipt.provenanceRoot = basis
    citations.set(digest(query), receipt)
  }
  const programRef = put({
    kind: "program.v1",
    subjectParcelId,
    county: "palm-beach",
    jurisdiction: "J",
    marketArea: "N",
    strategy: "build-to-sell",
    product: "single-family",
    units: 1,
    lotSqft: 6000,
    finishedSqft: 1500,
    ...dates,
    legalBasis: variant === "discretionary" ? "discretionary" : "by-right",
    identityRef: basis,
    jurisdictionRef: basis,
    yieldRef: basis,
    controllingConstraint: "density",
  })
  for (const purpose of ["identity", "jurisdiction", "yield"] as const)
    attest(programRef, purpose, basis)
  const marketPolicyRef = put({
    kind: "market-policy.v1",
    ...dates,
    expiresOn: variant === "stale-policy" ? "2026-05-01" : dates.expiresOn,
    minimumPerLane: variant === "higher-minimum" ? 4 : 2,
    lookbackDays: 365,
    areaToleranceBps: 2500,
    policyBasis: basis,
  })
  attest(marketPolicyRef, "market-policy", basis)
  const item = (cents: number) => ({ cents, basisRef: basis })
  const costProfileRef = put({
    kind: "fixed-one-home-costs.v1",
    programRef,
    ...dates,
    currency: "USD",
    termMonths: 12,
    financeBasis: "fixed-charges-for-term",
    profitBasis: "fixed-dollar",
    hard: item(variant === "no-bid" ? 70000000 : variant === "cost-bump" ? 31000000 : 30000000),
    soft: item(2000000),
    site: item(1000000),
    permits: item(500000),
    contingency: item(500000),
    selling: item(500000),
    carry: item(250000),
    financing: item(250000),
    profit: item(5000000),
    financingCeiling: item(19500000),
  })
  for (const purpose of [
    "hard",
    "soft",
    "site",
    "permits",
    "contingency",
    "selling",
    "carry",
    "financing",
    "profit",
    "financingCeiling",
  ] as const)
    attest(costProfileRef, purpose, basis)
  const lane = (name: "land" | "finished-sale") => {
    const prices = name === "land" ? [10000000, 13200000, 16800000] : [58000000, 60000000, 62000000]
    const rows = prices.map((priceCents, i) => ({
      status: "candidate",
      parcelId: String((name === "land" ? 10 : 20) + i).padStart(17, "0"),
      saleDate:
        variant === "future" ? "2026-07-01" : variant === "stale" ? "2020-01-10" : "2026-02-01",
      priceCents,
    }))
    const selections = rows.map((row, i) => {
      const book = name === "land" ? 100 : 200,
        page = name === "land" && variant === "duplicate" ? 1 : i + 1
      const eventId = variant === "alias" ? `other-${i}` : `PBC:OR:${book}:${page}`
      const transactionRef = put({
        kind: "deed.v1",
        county: "palm-beach",
        eventId,
        book,
        page,
        parcelIds: variant === "multi-parcel" ? [row.parcelId, "1".repeat(17)] : [row.parcelId],
        saleDate: row.saleDate,
        considerationCents: row.priceCents,
        qualification: "qualified-arm-length",
        recordingRef: "d".repeat(64),
        qualificationRef: "c".repeat(64),
      })
      const productRef = put({
        kind: "at-sale-product.v1",
        eventId,
        parcelId: row.parcelId,
        asOfSale: row.saleDate,
        jurisdiction: "J",
        marketArea: variant === "wrong-market" ? "X" : "N",
        use:
          name === "land"
            ? "vacant-land"
            : variant === "wrong-product"
              ? "multifamily"
              : "completed-single-family",
        units: name === "land" ? 0 : 1,
        lotSqft: [5000, 6000, 7000][i],
        finishedSqft: name === "land" ? 0 : 1500,
        productSourceRef: "b".repeat(64),
      })
      attest(transactionRef, "recording", "d".repeat(64), row.saleDate)
      attest(transactionRef, "sale-qualification", "c".repeat(64), row.saleDate)
      attest(productRef, "sale-product", "b".repeat(64), row.saleDate)
      if (variant === "wrong-hash") records.set(productRef, { kind: "changed" })
      return {
        decision: variant === "exclusion" && i > 0 ? "exclude" : "include",
        reason: variant === "exclusion" && i > 0 ? "outside-policy" : "comparable",
        transactionRef: variant === "missing-deed" ? "0".repeat(64) : transactionRef,
        productRef,
      }
    })
    if (variant === "repeat-row") {
      const first = rows[0],
        selected = selections[0]
      if (first && selected) {
        rows.push(first)
        selections.push(selected)
      }
    }
    const sourceRef = digest("page-" + name)
    const response = createPalmBeachPropertySalesResult({
      capturedAt: asOf + "T00:00:00Z",
      subject: { kind: "found", parcelId: subjectParcelId, neighborhood: "N" },
      lookup: {
        parcelId: subjectParcelId,
        address: "SYNTHETIC",
        purpose: name === "land" ? "land-comps" : "resale-comps",
      },
      response: {
        kind: "json",
        statusCode: 200,
        finalUrl: "https://invalid.test",
        payload: {
          exceededTransferLimit: variant === "partial" && name === "land",
          features: rows.map((row) => ({
            attributes: {
              PARID: row.parcelId,
              NBHD: "N",
              MUNICIPALITY: "J",
              SITE_ADDR_STR: "PRIVATE",
              ACRES: 1,
              SALE_DATE: row.saleDate,
              PRICE: row.priceCents / 100,
              PROPERTY_USE: name === "land" ? "VACANT" : "SINGLE FAMILY",
              IMPRV_MRKT: name === "land" ? 0 : 1,
              LAND_MARKET: 1,
              MONTHS_SINCE_SALE: 0,
              YRBLT: null,
            },
          })),
        },
      },
    })
    if (!response.discovery)
      throw new Error("Synthetic page did not reach the real discovery reader")
    const enumerationRef = put({
      kind: "enumeration.v1",
      lane: name,
      subjectParcelId,
      asOf,
      marketPolicyRef,
      marketArea: "N",
      totalRows: variant === "short-enumeration" ? rows.length + 1 : rows.length,
      orderedPages: [sourceRef],
      sourceIndexRef: basis,
    })
    const retrievalRef = put({
      kind: "retrieval.v1",
      lane: name,
      subjectParcelId,
      asOf,
      marketPolicyRef,
      marketArea: "N",
      enumerationRef,
      expectedRows: rows.length,
      pages: [{ sourceRef, ...response.discovery }],
    })
    attest(enumerationRef, "enumeration", basis)
    attest(retrievalRef, "retrieval-page", sourceRef)
    return {
      retrievalRef,
      selections: selections.map((s, i) => {
        const crosswalkRef = put({
          kind: "row-deed-crosswalk.v1",
          retrievalRef,
          sourcePageRef: sourceRef,
          pageRow: i,
          transactionRef: s.transactionRef,
          resolution: variant === "unlinked-row" ? "ambiguous" : "unique-recording-reference",
          linkSourceRef: "9".repeat(64),
        })
        attest(crosswalkRef, "row-deed-crosswalk", "9".repeat(64), rows[i]?.saleDate)
        return { ...s, crosswalkRef }
      }),
    }
  }
  const proposal = {
    version: "single-home-comp-packet.v1",
    scope,
    asOf,
    subjectParcelId,
    programRef,
    marketPolicyRef,
    costProfileRef: variant === "missing-cost" ? null : costProfileRef,
    lanes: { land: lane("land"), "finished-sale": lane("finished-sale") },
  }
  const reviewed = digest(
    variant === "different-subject" ? { ...proposal, subjectParcelId: "8".repeat(17) } : proposal,
  )
  const authority = {
    async load(_scope: typeof scope, ref: string) {
      return records.get(ref) ?? null
    },
    async cite(_scope: typeof scope, q: CitationQuery) {
      return citations.get(digest(q)) ?? null
    },
    async review(_scope: typeof scope, packetSha256: string) {
      return variant !== "no-review" && packetSha256 === reviewed
        ? {
            scope: variant === "mis-scoped" ? { ...scope, workspaceId: "other" } : scope,
            packetSha256,
            principalId: "reviewer_1",
            approvalId: "approval_1",
          }
        : null
    },
  }
  return {
    proposal:
      variant === "changed"
        ? { ...proposal, asOf: "2026-06-02" }
        : variant === "different-subject"
          ? { ...proposal, subjectParcelId: "8".repeat(17) }
          : proposal,
    authority,
    records: [...records].map(([sha256, payload]) => ({ sha256, payload })),
    citations: [...citations.values()],
  }
}
