import type {
  PalmBeachPropertySalesHttpClient,
  PalmBeachPropertySalesHttpClientResult,
} from "@byright/data"
import type { CandidateCounts } from "./development-opportunity-stages.js"

export type SalesAttempt = {
  readonly lane: keyof CandidateCounts
  readonly operation: "subject" | "neighborhood"
  readonly status: "received" | "rejected"
}

const unavailable = { kind: "blocked", reason: "Sales observation unavailable." } as const

// Reject incomplete/oversized envelopes before R4 parses or ranks the rows. A received
// response is not a semantic acceptance: subject reconciliation remains R4's responsibility.
function acceptedWireResponse(response: PalmBeachPropertySalesHttpClientResult) {
  if (
    response.kind !== "json" ||
    !Number.isInteger(response.statusCode) ||
    response.statusCode < 200 ||
    response.statusCode >= 300
  )
    return false
  const body = response.payload
  return (
    typeof body === "object" &&
    body !== null &&
    "features" in body &&
    Array.isArray(body.features) &&
    body.features.length <= 256 &&
    !("error" in body) &&
    (!("exceededTransferLimit" in body) || body.exceededTransferLimit === false)
  )
}

export function recordedSalesTransport(
  source: PalmBeachPropertySalesHttpClient,
  lane: keyof CandidateCounts,
  attempts: SalesAttempt[],
): PalmBeachPropertySalesHttpClient {
  async function read(
    operation: SalesAttempt["operation"],
    get: () => Promise<PalmBeachPropertySalesHttpClientResult>,
  ) {
    try {
      const response = await get()
      if (acceptedWireResponse(response)) {
        attempts.push({ lane, operation, status: "received" })
        return response
      }
    } catch {
      // The transport is an external boundary; arbitrary exceptions can contain URLs and parcel IDs.
    }
    attempts.push({ lane, operation, status: "rejected" })
    return unavailable
  }
  return {
    querySubjectByPcn: (pcn) => read("subject", () => source.querySubjectByPcn(pcn)),
    querySalesByNeighborhood: (area) =>
      read("neighborhood", () => source.querySalesByNeighborhood(area)),
  }
}
