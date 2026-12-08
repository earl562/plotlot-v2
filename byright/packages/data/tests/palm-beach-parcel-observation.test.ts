import { expect, it } from "vitest"
import { observePalmBeachParcel } from "../src/palm-beach-parcel-observation.js"

// Invented responses only. No county rows, private leads or live requests.
const pcn = "99999999999999999"
const row = {
  PARID: pcn,
  PARCEL_NUMBER: pcn,
  SITE_ADDR_STR: "SYNTHETIC WAY",
  MUNICIPALITY: "Synthetic City",
  ACRES: 1,
}
const feature = { attributes: row }
const query = { parcelId: pcn, municipality: "Synthetic City" }
const request = async (payload: unknown, input = query) =>
  observePalmBeachParcel(input, { mode: "synthetic", fetch: async () => Response.json(payload) })

it("rejects conflicting duplicate fields in the raw county response and caps decoded bytes", async () => {
  const valid = JSON.stringify({ features: [feature] })
  for (const raw of [
    valid.replace('"PARID":', '"PA\\u0052ID":"conflict","PARID":'),
    valid.padEnd(32_769),
  ]) {
    const result = await observePalmBeachParcel(query, {
      mode: "synthetic",
      fetch: async () => new Response(raw),
    })
    expect(result.status).toBe("identity-unavailable")
    expect(result.attempt.contentSha256).toBe(null)
  }
})

it("asks only for exact parcel identity fields, then links a unique complete row to a current attempt", async () => {
  const before = Date.now()
  let seen: Request | undefined
  const result = await observePalmBeachParcel(query, {
    mode: "synthetic",
    fetch: async (input) => {
      seen = new Request(input)
      return Response.json({ features: [feature] })
    },
  })
  const url = new URL(seen?.url ?? "")
  expect(url.pathname.endsWith("/FeatureServer/0/query")).toBe(true)
  expect(url.searchParams.get("where")).toBe("PARID='99999999999999999'")
  expect(url.searchParams.get("outFields")?.split(",").sort()).toEqual([
    "ACRES",
    "MUNICIPALITY",
    "PARCEL_NUMBER",
    "PARID",
    "SITE_ADDR_STR",
  ])
  expect(url.searchParams.get("returnGeometry")).toBe("false")
  expect(seen?.redirect).toBe("error")
  expect(result.status).toBe("observed")
  if (result.status !== "observed") throw new TypeError("Expected observation")
  expect(result.parcel).toMatchObject({
    parcelId: pcn,
    address: "SYNTHETIC WAY, Synthetic City, FL",
    municipality: "Synthetic City",
    lotAreaSquareFeet: 43560,
  })
  expect(Date.parse(result.attempt.capturedAt)).toBeGreaterThanOrEqual(before)
  expect(Date.parse(result.attempt.capturedAt)).toBeLessThanOrEqual(Date.now())
  expect(result.attempt.mode).toBe("synthetic")
  expect(result.attempt.source).toBe("pbc-county-gis-parcels-layer0-v1")
  expect(result.parcel.evidenceId).toMatch(/^sha256:[a-f0-9]{64}$/)
})

it("abstains on wrong IDs, wrong situs, ambiguity, truncation, error responses and extra private fields", async () => {
  for (const [payload, status] of [
    [{ features: [feature, feature] }, "identity-ambiguous"],
    [{ features: [feature], exceededTransferLimit: true }, "identity-unavailable"],
    [{ features: [feature], error: { code: 500 } }, "identity-unavailable"],
    [{ features: [] }, "identity-unavailable"],
    ...[
      [{ PARID: "8".repeat(17) }, "identity-conflict"],
      [{ PARCEL_NUMBER: "8".repeat(17) }, "identity-conflict"],
      [{ MUNICIPALITY: "Different City" }, "identity-conflict"],
      [{ MUNICIPALITY: null, CITYNAME: "Synthetic City" }, "identity-unavailable"],
      [{ PARCEL_NUMBER: null }, "identity-unavailable"],
      [{ ACRES: 0 }, "identity-unavailable"],
      [{ OWNER_NAME1: "SYNTHETIC PRIVATE" }, "identity-unavailable"],
    ].map(([override, status]) => [
      { features: [{ attributes: { ...row, ...(typeof override === "object" ? override : {}) } }] },
      status,
    ]),
  ])
    expect((await request(payload)).status).toBe(status)
  let calls = 0
  expect(
    (
      await observePalmBeachParcel(
        { ...query, parcelId: "x" + pcn },
        {
          mode: "synthetic",
          fetch: async () => {
            calls++
            return Response.json({ features: [feature] })
          },
        },
      )
    ).status,
  ).toBe("identity-unavailable")
  expect(calls).toBe(0)
  expect((await observePalmBeachParcel(query, { mode: "disabled" })).attempt.mode).toBe("disabled")
})
