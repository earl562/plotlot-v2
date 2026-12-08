import { afterEach, expect, it, vi } from "vitest"
import { analyzeDevelopmentOpportunity } from "@byright/workflows"
import { command, feature, given, pcn, parcel } from "./synthetic-opportunity.js"

afterEach(() => vi.unstubAllGlobals())

it("never uses a default network client when the internal sales transport is absent", async () => {
  const { ports } = given()
  const network = vi.fn().mockRejectedValue(new Error("forbidden network"))
  vi.stubGlobal("fetch", network)
  const { salesTransport: _omitted, ...missing } = ports
  // Reflect models an incomplete internal JS consumer without lying to the type checker.
  const result = await Reflect.apply(analyzeDevelopmentOpportunity, null, [command, missing])
  expect(network).not.toHaveBeenCalled()
  expect(result.code).toBe("sales-unavailable")
})

it.each([
  ["property-identity", "market-evidence"],
  ["property-identity", "underwriting"],
] as const)("does not call a partial request complete when prerequisites are absent (%s, %s)", async (first, last) => {
  const { ports, calls } = given()
  expect(
    (
      await analyzeDevelopmentOpportunity(
        { ...command, requested_fact_families: [first, last] },
        ports,
      )
    ).code,
  ).toBe("unsupported-scope")
  expect(calls).toEqual([])
})

it("does not leak malformed host commands or throwing observation/provider payloads", async () => {
  const { ports, calls } = given()
  const bad = await analyzeDevelopmentOpportunity({ ...command, PRIVATE_UNTRUSTED_KEY: 1 }, ports)
  expect(bad.code).toBe("command-invalid")
  expect(JSON.stringify(bad)).not.toContain("PRIVATE_UNTRUSTED_KEY")
  expect(calls).toEqual([])
  const fail = async () => {
    throw new Error("PRIVATE_UNTRUSTED_KEY")
  }
  for (const [changed, code] of [
    [{ readParcels: fail }, "identity-unavailable"],
    [{ readZoning: fail }, "local-truth-unavailable"],
    [{ readRule: fail }, "legal-capacity-unavailable"],
    [{ readProgram: fail }, "program-ineligible"],
    [
      { salesTransport: { querySubjectByPcn: fail, querySalesByNeighborhood: fail } },
      "sales-unavailable",
    ],
  ] as const) {
    const result = await analyzeDevelopmentOpportunity(command, { ...ports, ...changed })
    expect(result.code).toBe(code)
    expect(JSON.stringify(result)).not.toContain("PRIVATE_UNTRUSTED_KEY")
  }
})

it.each([
  ["HTTP failure", 503, { features: [feature("8".repeat(17))] }],
  [
    "incomplete response",
    200,
    { features: [feature("8".repeat(17))], exceededTransferLimit: true },
  ],
  ["source error", 200, { features: [feature("8".repeat(17))], error: { code: 400 } }],
  [
    "outside record budget",
    200,
    { features: Array.from({ length: 257 }, () => feature("8".repeat(17))) },
  ],
] as const)("does not consume %s as neighborhood evidence", async (_label, statusCode, payload) => {
  const { ports, calls } = given()
  const result = await analyzeDevelopmentOpportunity(command, {
    ...ports,
    salesTransport: {
      ...ports.salesTransport,
      async querySalesByNeighborhood() {
        calls.push("neighborhood")
        return { kind: "json", statusCode, payload, finalUrl: "https://synthetic.invalid/query" }
      },
    },
  })
  expect(result).toMatchObject({
    code: "sales-unavailable",
    candidateCounts: { land: 0, "finished-sale": 0 },
  })
  expect(calls).toEqual(["parcel", "zoning", "rule", "program", "subject", "neighborhood"])
})

it("rejects an expired evaluation clock before reading any parcel", async () => {
  const { ports, calls } = given()
  expect(
    (await analyzeDevelopmentOpportunity(command, { ...ports, asOf: command.host.deadline_at }))
      .code,
  ).toBe("run-window-invalid")
  expect(calls).toEqual([])
})

it("binds pending reads to the original program, identity and requested scope", async () => {
  const { ports, calls } = given()
  const submitted = structuredClone({
    ...command,
    opportunity: { ...command.opportunity },
    requested_fact_families: [...command.requested_fact_families],
  })
  const pending = Promise.withResolvers<unknown>()
  const run = analyzeDevelopmentOpportunity(submitted, {
    ...ports,
    async readParcels(key) {
      calls.push(key.parcelId)
      return pending.promise
    },
  })
  submitted.opportunity.parcel_id = "8".repeat(17)
  submitted.opportunity.development_program_id = "something-else"
  submitted.requested_fact_families.length = 0
  pending.resolve([parcel])
  expect((await run).code).toBe("candidate-review-required")
  expect(calls[0]).toBe(pcn)
})
