import { describe, expect, it, vi } from "vitest"
import {
  createPalmBeachPropertySalesClient,
  type PalmBeachPropertySalesHttpClientResult,
} from "../src/index.js"

// Invented identifiers, labels, dates and values; these are identity cases, not pricing evidence.
const formattedSubject = "99-99-99-99-99-999-0001"
const subjectPcn = "99999999999990001"
const otherPcn = "99999999999990002"
const address = "SYNTHETIC SUBJECT"
const neighborhood = "SYNTHETIC NEIGHBORHOOD"

function feature(parcelId: string, saleDate = "2026-01-12") {
  return {
    attributes: {
      PARID: parcelId,
      NBHD: neighborhood,
      SITE_ADDR_STR: "SYNTHETIC SALE",
      MUNICIPALITY: null,
      ACRES: 1,
      SALE_DATE: saleDate,
      PRICE: 500,
      PROPERTY_USE: "VACANT",
      YRBLT: null,
      LAND_MARKET: 500,
      IMPRV_MRKT: 0,
      MONTHS_SINCE_SALE: 1,
    },
  }
}

function response(payload: unknown) {
  return {
    kind: "json",
    payload,
    finalUrl: "https://synthetic.invalid/query",
    statusCode: 200,
  } as const
}

function givenSubject(subjectPayload: unknown, capturedAt?: string) {
  const requests: string[] = []
  const client = createPalmBeachPropertySalesClient({
    ...(capturedAt === undefined ? {} : { capturedAt }),
    httpClient: {
      async querySubjectByPcn(pcn) {
        requests.push(`subject:${pcn}`)
        return response(subjectPayload)
      },
      async querySalesByNeighborhood(area) {
        requests.push(`neighborhood:${area}`)
        // Subject prior sale must be excluded, but different sales of another parcel remain.
        return response({
          features: [feature(subjectPcn), feature(otherPcn), feature(otherPcn, "2025-12-03")],
        })
      },
    },
  })
  return async (parcelId = formattedSubject) => {
    const result = await client.lookupCompEvidence({ address, parcelId, purpose: "land-comps" })
    return { requests, result }
  }
}

describe("Palm Beach sales subject identity", () => {
  it.each([
    ["the original subject", subjectPcn, "found"],
    ["the replacement subject", otherPcn, "blocked"],
  ] as const)("binds %s to the request actually sent across the async lookup", async (_label, returnedPcn, expected) => {
    const subject = Promise.withResolvers<PalmBeachPropertySalesHttpClientResult>()
    const searches: string[] = []
    const client = createPalmBeachPropertySalesClient({
      httpClient: {
        async querySubjectByPcn(pcn) {
          searches.push(`subject:${pcn}`)
          return subject.promise
        },
        async querySalesByNeighborhood(area) {
          searches.push(`area:${area}`)
          return response({ features: [] })
        },
        async querySalesNearPoint(point) {
          searches.push(`point:${point.latitude},${point.longitude}`)
          return response({
            features: [
              {
                attributes: {
                  ...feature(otherPcn).attributes,
                  PROPERTY_USE: "MULTI",
                  IMPRV_MRKT: 250,
                },
              },
            ],
          })
        },
      },
    })
    const input = {
      parcelId: formattedSubject,
      address,
      point: { latitude: 1, longitude: 2 },
      maxAllowedUnits: 2,
      purpose: "resale-comps" as const,
    }
    const pending = client.lookupCompEvidence(input)
    input.parcelId = otherPcn
    input.address = "REPLACEMENT ADDRESS"
    input.point.latitude = 3
    subject.resolve(response({ features: [feature(returnedPcn)] }))
    const result = await pending
    expect(result.kind).toBe(expected)
    if (result.kind === "found") {
      expect(searches).toEqual([`subject:${subjectPcn}`, `area:${neighborhood}`, "point:1,2"])
      expect(result.evidence.excerpt).toContain(address)
      expect(result.evidence.excerpt).not.toContain(input.address)
    } else {
      expect(searches).toEqual([`subject:${subjectPcn}`])
    }
  })

  it.each([
    ["formatted request", formattedSubject, subjectPcn],
    ["formatted response", subjectPcn, formattedSubject],
  ])("uses only the exact subject neighborhood (%s)", async (_label, request, returned) => {
    const replayTime = "2026-03-01T00:00:00Z"
    const lookup = givenSubject(
      { features: [{ attributes: { ...feature(returned).attributes, PARCEL_NUMBER: request } }] },
      replayTime,
    )
    const { requests, result } = await lookup(request)
    expect(requests).toEqual([`subject:${subjectPcn}`, `neighborhood:${neighborhood}`])
    expect(result.kind).toBe("found")
    if (result.kind !== "found") throw new TypeError("Expected a resolved synthetic subject")
    expect(result.comps.map((row) => row.id)).toEqual([
      `palm_beach_live_land-comps_${otherPcn}_20260112`,
      `palm_beach_live_land-comps_${otherPcn}_20251203`,
    ])
    expect(result.evidence.sourceUrl).toBe("https://synthetic.invalid/query")
    expect(result.evidence.capturedAt).toBe(replayTime)
  })

  it.each([
    ["neighbor only", { features: [feature(otherPcn)] }, /match/i],
    [
      "neighbor then exact",
      { features: [feature(otherPcn), feature(subjectPcn)] },
      /multiple|ambiguous/i,
    ],
    [
      "duplicate exact",
      { features: [feature(subjectPcn), feature(subjectPcn)] },
      /multiple|ambiguous/i,
    ],
    ["no rows", { features: [] }, /no .*row/i],
    ["malformed envelope", { error: { code: 400 } }, /payload/i],
    ["missing attributes", { features: [{ attributes: null }] }, /row/i],
    ["invalid returned PCN", { features: [feature(`X${subjectPcn}`)] }, /PCN|parcel/i],
    [
      "conflicting parcel aliases",
      {
        features: [{ attributes: { ...feature(subjectPcn).attributes, PARCEL_NUMBER: otherPcn } }],
      },
      /match|conflict/i,
    ],
    [
      "blank neighborhood",
      { features: [{ attributes: { ...feature(subjectPcn).attributes, NBHD: "  " } }] },
      /row|neighborhood/i,
    ],
    [
      "truncated result",
      { features: [feature(subjectPcn)], exceededTransferLimit: true },
      /incomplete|truncated/i,
    ],
  ] as const)("blocks %s before any comp search without exposing identity", async (_label, payload, reason) => {
    const { requests, result } = await givenSubject(payload)()
    expect(requests).toEqual([`subject:${subjectPcn}`])
    expect(result.kind).toBe("blocked")
    if (result.kind !== "blocked") throw new TypeError("Expected blocked subject")
    expect(result.reason).toMatch(reason)
    for (const privateValue of [subjectPcn, formattedSubject, otherPcn, address, neighborhood]) {
      expect(result.reason).not.toContain(privateValue)
    }
  })

  it("timestamps newly retrieved evidence at lookup time by default", async () => {
    vi.useFakeTimers()
    try {
      vi.setSystemTime(new Date("2029-01-01T00:00:00Z"))
      const lookup = givenSubject({ features: [feature(subjectPcn)] })
      vi.setSystemTime(new Date("2030-01-01T00:00:00Z"))
      const { result } = await lookup()
      expect(result.kind).toBe("found")
      if (result.kind !== "found") throw new TypeError("Expected synthetic evidence")
      expect(result.evidence.capturedAt).toBe("2030-01-01T00:00:00.000Z")
    } finally {
      vi.useRealTimers()
    }
  })

  it.each([
    [
      "subject",
      { kind: "blocked", reason: subjectPcn, statusCode: 403 },
      /subject request blocked.*403/i,
    ],
    ["subject", { kind: "failed", reason: address }, /subject request failed/i],
    [
      "sales",
      { kind: "blocked", reason: neighborhood, statusCode: 429 },
      /sales request blocked.*429/i,
    ],
    ["sales", { kind: "failed", reason: formattedSubject }, /sales request failed/i],
    ["sales", response({ features: [] }), /0 vacant-land sale rows/i],
  ] satisfies [
    string,
    PalmBeachPropertySalesHttpClientResult,
    RegExp,
  ][])("keeps the %s failure diagnosable without raw identifiers", async (stage, failure, message) => {
    const client = createPalmBeachPropertySalesClient({
      httpClient: {
        async querySubjectByPcn() {
          return stage === "subject" ? failure : response({ features: [feature(subjectPcn)] })
        },
        async querySalesByNeighborhood() {
          return failure
        },
      },
    })
    const result = await client.lookupCompEvidence({
      address,
      parcelId: formattedSubject,
      purpose: "land-comps",
    })
    expect(result.kind).toBe("blocked")
    if (result.kind !== "blocked") throw new TypeError("Expected a redacted rejection")
    expect(result.reason).toMatch(message)
    for (const privateValue of [subjectPcn, formattedSubject, address, neighborhood])
      expect(result.reason).not.toContain(privateValue)
  })

  it.each([
    "",
    "---",
    `X${subjectPcn}`,
    "123",
  ])("does not query with a malformed request PCN (%s)", async (parcelId) => {
    const { requests, result } = await givenSubject({ features: [feature(parcelId)] })(parcelId)
    expect(requests).toEqual([])
    expect(result.kind).toBe("blocked")
  })
})
