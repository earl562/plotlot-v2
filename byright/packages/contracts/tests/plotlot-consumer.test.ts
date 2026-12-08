import { readFile } from "node:fs/promises"
import { fileURLToPath } from "node:url"
import { describe, expect, expectTypeOf, it } from "vitest"
import { assertProtocolComponent, PlotLotProtocolClient } from "@byright/contracts"
import type {
  EngineRevisionProjectionV1,
  OpportunityCommandV1,
  ProtocolErrorV1,
} from "@byright/contracts"

const generatedSchema = fileURLToPath(import.meta.resolve("@byright/contracts/openapi.json"))

const validCommand: OpportunityCommandV1 = {
  schema_version: "OpportunityCommandV1",
  host: {
    protocol_version: "plotlot-byright.v1",
    tenant_id: "tenant_alpha",
    workspace_id: "workspace_alpha",
    host_analysis_id: "analysis_alpha",
    host_run_id: "hostrun_alpha",
    request_id: "request_alpha",
    idempotency_key: "idem-alpha-000001",
    request_sha256: "a".repeat(64),
    submitted_at: "2026-07-27T12:00:00Z",
    deadline_at: "2026-07-27T12:10:00Z",
  },
  actor: {
    actor_type: "user",
    actor_id: "user_alpha",
    tenant_id: "tenant_alpha",
    role: "analyst",
    capabilities: ["analysis:create"],
    verified_at: "2026-07-27T12:00:00Z",
    token_id: "token_alpha",
  },
  opportunity: {
    external_id: "external_alpha",
    address: "100 Redacted Avenue, Miami, FL",
    county: "miami-dade",
    municipality: "Miami",
    development_program_id: "program_alpha",
    parcel_id: null,
  },
  acquisition_profile: {
    buyer_kind: "general-contractor-developer",
    strategy: "build-to-sell",
    target_margin_basis_points: 2_500,
    asking_price_cents: null,
  },
  requested_fact_families: [
    "property-identity",
    "local-truth",
    "constraints-capacity",
    "market-evidence",
    "underwriting",
    "opportunity-analysis",
  ],
}

const widenedRevision: EngineRevisionProjectionV1 = {
  schema_version: "EngineRevisionProjectionV1",
  engine_run_id: "engrun_alpha",
  engine_revision_id: "engrev_alpha",
  revision_number: 1,
  parent_engine_revision_id: null,
  processing_status: "running",
  readiness_status: "provisional",
  pricing_status: "unpriced",
  review_status: "unreviewed",
  release_status: "released",
  evidence_ids: [],
  blocker_codes: [],
  projection_sha256: "b".repeat(64),
  created_at: "2026-07-27T12:00:00Z",
}

const driftedError: ProtocolErrorV1 = {
  schema_version: "ProtocolErrorV1",
  code: "STALE_REVISION",
  category: "conflict",
  retryable: false,
  http_status: 409,
  message: "revision does not match",
  request_id: "request_alpha",
  engine_run_id: "engrun_alpha",
  engine_revision_id: "engrev_alpha",
}

async function openApiDocument(): Promise<unknown> {
  return JSON.parse(await readFile(generatedSchema, "utf8"))
}

describe("PlotLot generated protocol consumer", () => {
  it("forwards a create command to the validating opportunity transport", async () => {
    const document = await openApiDocument()
    const client = new PlotLotProtocolClient({
      async request({ method, path, body }) {
        if (method !== "POST" || path !== "/api/v1/engine/opportunities") {
          throw new Error("unknown engine operation")
        }
        assertProtocolComponent(document, "OpportunityCommandV1", body)
        throw new Error("expected the invalid key to be rejected")
      },
    })
    await expect(
      client.createOpportunity({
        ...validCommand,
        host: { ...validCommand.host, idempotency_key: "short" },
      }),
    ).rejects.toThrow(/\.host\.idempotency_key/)
  })
  it.each(["mecklenburg", "gaston"] as const)("admits %s on the generated wire", async (county) => {
    const subject = {
      ...validCommand.opportunity,
      county,
    } satisfies OpportunityCommandV1["opportunity"]
    const command = { ...validCommand, opportunity: subject }
    const document = await openApiDocument()
    expect(() => assertProtocolComponent(document, "OpportunityCommandV1", command)).not.toThrow()
  })

  it("preserves typed run and revision IDs when conditional release constraints exist", () => {
    expectTypeOf<EngineRevisionProjectionV1>().toMatchTypeOf<{
      readonly engine_revision_id: string
      readonly engine_run_id: string
    }>()
  })

  it("accepts a complete generated opportunity command", async () => {
    // Given: a command compiled against generated transport types.
    const document = await openApiDocument()

    // When: it crosses the generated schema boundary.
    const parse = () => assertProtocolComponent(document, "OpportunityCommandV1", validCommand)

    // Then: the consumer accepts every required context and deadline.
    expect(parse).not.toThrow()
  })

  it.each([
    [
      "timezone missing",
      { ...validCommand, actor: { ...validCommand.actor, verified_at: "2026-12-08T12:00:00" } },
    ],
    [
      "impossible calendar date",
      { ...validCommand, actor: { ...validCommand.actor, verified_at: "2026-02-30T12:00:00Z" } },
    ],
    [
      "out-of-scope county",
      { ...validCommand, opportunity: { ...validCommand.opportunity, county: "san-diego" } },
    ],
    [
      "invalid asking price",
      {
        ...validCommand,
        acquisition_profile: { ...validCommand.acquisition_profile, asking_price_cents: 0 },
      },
    ],
    [
      "overlong municipality",
      {
        ...validCommand,
        opportunity: { ...validCommand.opportunity, municipality: "x".repeat(201) },
      },
    ],
    ["unknown version", { ...validCommand, schema_version: "OpportunityCommandV2" }],
    [
      "host ID family loss",
      { ...validCommand, host: { ...validCommand.host, host_run_id: "engrun_wrong" } },
    ],
    ["auth context loss", { ...validCommand, actor: undefined }],
    [
      "missing deadline",
      { ...validCommand, host: { ...validCommand.host, deadline_at: undefined } },
    ],
  ])("rejects %s poison", async (_name, poison) => {
    // Given: one incompatible mutation of a generated command.
    const document = await openApiDocument()

    // When: the mutation crosses the consumer boundary.
    const parse = () => assertProtocolComponent(document, "OpportunityCommandV1", poison)

    // Then: the generated schema rejects it.
    expect(parse).toThrow()
  })

  it("rejects evidence loss and aggregate status widening", async () => {
    // Given: a released revision whose component states remain incomplete.
    const document = await openApiDocument()

    // When: it crosses the revision projection boundary.
    const parse = () =>
      assertProtocolComponent(document, "EngineRevisionProjectionV1", widenedRevision)

    // Then: release cannot exceed evidence, readiness, pricing, or review.
    expect(parse).toThrow()
  })

  it("rejects error-code drift", async () => {
    // Given: a typed error projection with an undeclared wire code.
    const document = await openApiDocument()
    const poison = { ...driftedError, code: "UNDECLARED_ENGINE_ERROR" }

    // When: it crosses the generated error boundary.
    const parse = () => assertProtocolComponent(document, "ProtocolErrorV1", poison)

    // Then: the consumer rejects error drift.
    expect(parse).toThrow()
  })

  it.each([
    ["missing evidence", { evidence_ids: [] }],
    ["unresolved blocker", { blocker_codes: ["approval-required"] }],
  ])("rejects an otherwise complete release with %s", async (_reason, change) => {
    const revision = {
      ...widenedRevision,
      processing_status: "complete",
      readiness_status: "ready",
      pricing_status: "evidence-supported",
      review_status: "approved",
      evidence_ids: ["evidence_alpha"],
      ...change,
    }
    const document = await openApiDocument()
    expect(() =>
      assertProtocolComponent(document, "EngineRevisionProjectionV1", revision),
    ).toThrow()
  })

  it("requires retryability to be a boolean on an unavailable response", async () => {
    const document = await openApiDocument()
    const error = {
      ...driftedError,
      code: "ENGINE_UNAVAILABLE",
      category: "transient",
      http_status: 503,
      retryable: true,
    }
    expect(() => assertProtocolComponent(document, "ProtocolErrorV1", error)).not.toThrow()
    expect(() =>
      assertProtocolComponent(document, "ProtocolErrorV1", { ...error, retryable: "true" }),
    ).toThrow()
  })
})
