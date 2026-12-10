import {
  createPalmBeachPropertySalesClient,
  type DiscoveryPage,
  type PalmBeachPropertySalesHttpClient,
} from "@byright/data"
import type { CandidateCounts, ReadKey, ReviewCode } from "./development-opportunity-stages.js"
import { recordedSalesTransport, type SalesAttempt } from "./sales-attempts.js"

// Only a single-family build-to-sell screen is wired. Required lanes come from that program,
// never from caller-declared lanes or pricingReadiness. R4 records are candidates, not events.
const requiredLanes = [
  ["land", "land-comps"],
  ["finished-sale", "resale-comps"],
] as const

export async function resolveMarketEvidence(
  key: ReadKey,
  address: string,
  salesTransport: PalmBeachPropertySalesHttpClient,
): Promise<{
  readonly code: ReviewCode
  readonly counts: CandidateCounts
  readonly attempts: readonly SalesAttempt[]
  readonly discovery: Readonly<Partial<Record<keyof CandidateCounts, DiscoveryPage>>>
}> {
  const counts = { land: 0, "finished-sale": 0 }
  const attempts: SalesAttempt[] = []
  const discovery: Partial<Record<keyof CandidateCounts, DiscoveryPage>> = {}
  if (
    typeof salesTransport?.querySubjectByPcn !== "function" ||
    typeof salesTransport.querySalesByNeighborhood !== "function"
  )
    return { code: "sales-unavailable", counts, attempts, discovery }
  for (const [lane, purpose] of requiredLanes) {
    const sales = createPalmBeachPropertySalesClient({
      httpClient: recordedSalesTransport(salesTransport, lane, attempts),
      capturedAt: key.asOf,
    })
    const result = await sales
      .lookupCompEvidence({
        address,
        parcelId: key.parcelId,
        purpose,
        expectedSitus: { street: address.split(",")[0] ?? "", municipality: key.municipality },
      })
      .catch(() => null)
    if (result?.discovery) discovery[lane] = result.discovery
    if (result === null || result.kind === "blocked")
      return { code: result?.code ?? "sales-unavailable", counts, attempts, discovery }
    counts[lane] = result.comps.length
  }
  return { code: "candidate-review-required", counts, attempts, discovery }
}
