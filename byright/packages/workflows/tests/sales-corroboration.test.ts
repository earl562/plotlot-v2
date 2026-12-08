import { expect, it } from "vitest"
import { createPalmBeachPropertySalesClient } from "../../data/src/index.js"
import { address, city, feature, given, pcn, street } from "./synthetic-opportunity.js"

it.each([
  { SITE_ADDR_STR: "CONFLICT" },
  { MUNICIPALITY: "CONFLICT" },
])("does not search a sales neighborhood when the exact PCN conflicts with corroborated situs (%o)", async (conflict) => {
  const subject = feature(pcn)
  const { ports, calls } = given({
    subjects: [{ attributes: { ...subject.attributes, ...conflict } }],
  })
  const adapter = createPalmBeachPropertySalesClient({ httpClient: ports.salesTransport })
  const result = await adapter.lookupCompEvidence({
    parcelId: pcn,
    address,
    purpose: "land-comps",
    expectedSitus: { street, municipality: city },
  })
  expect(calls).toEqual(["subject"])
  expect(result).toMatchObject({ kind: "blocked", code: "sales-subject-conflict" })
})
