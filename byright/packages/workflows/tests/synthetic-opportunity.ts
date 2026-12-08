import type { OpportunityCommandV1 } from "@byright/contracts"
import type { PalmBeachPropertySalesHttpClient } from "@byright/data"

// All identifiers, labels, dates and amounts below are invented; this is not a property corpus.
export const pcn = "9".repeat(17)
export const street = "SYNTHETIC SUBJECT"
export const city = "West Palm Beach"
export const address = `${street}, ${city}, FL`
export const command: OpportunityCommandV1 = {
  schema_version: "OpportunityCommandV1",
  host: {
    protocol_version: "plotlot-byright.v1",
    tenant_id: "tenant_test",
    workspace_id: "workspace_test",
    host_analysis_id: "analysis_test",
    host_run_id: "hostrun_test",
    request_id: "request_test",
    idempotency_key: "idem-synthetic-test",
    request_sha256: "a".repeat(64),
    submitted_at: "2026-01-01T12:00:00Z",
    deadline_at: "2026-01-01T12:10:00Z",
  },
  actor: {
    actor_type: "user",
    actor_id: "user_test",
    tenant_id: "tenant_test",
    role: "analyst",
    capabilities: ["analysis:create"],
    verified_at: "2026-01-01T12:00:00Z",
    token_id: "token_test",
  },
  opportunity: {
    external_id: "external_test",
    address,
    county: "palm-beach",
    municipality: city,
    development_program_id: "program_test",
    parcel_id: pcn,
  },
  acquisition_profile: {
    buyer_kind: "general-contractor-developer",
    strategy: "build-to-sell",
    target_margin_basis_points: 2500,
  },
  requested_fact_families: [
    "property-identity",
    "local-truth",
    "constraints-capacity",
    "market-evidence",
  ],
}

export const parcel = {
  parcelId: pcn,
  address,
  county: "palm-beach",
  municipality: city,
  state: "FL",
  lotAreaSquareFeet: 8000,
  evidenceId: "synthetic-parcel",
}
export const zoning = {
  parcelId: pcn,
  county: "palm-beach",
  municipality: city,
  district: "TEST",
  evidenceId: "synthetic-map",
}
export const rule = {
  county: "palm-beach",
  municipality: city,
  district: "TEST",
  permittedProduct: "single-family",
  minimumLotAreaPerUnit: 4800,
  evidenceId: "synthetic-rule",
}
export const program = {
  id: "program_test",
  strategy: "build-to-sell",
  product: "single-family",
  units: 1,
}

export function feature(id: string, improved = false) {
  return {
    attributes: {
      PARID: id,
      SITE_ADDR_STR: street,
      MUNICIPALITY: city,
      NBHD: "SYNTHETIC",
      ACRES: 1,
      SALE_DATE: "2025-12-01",
      PRICE: 200,
      PROPERTY_USE: improved ? "SINGLE FAMILY" : "VACANT",
      YRBLT: null,
      LAND_MARKET: 200,
      IMPRV_MRKT: improved ? 101 : 0,
      MONTHS_SINCE_SALE: 1,
    },
  }
}

export function given(
  options: {
    parcelRows?: unknown
    zoningRow?: unknown
    ruleRow?: unknown
    programRow?: unknown
    subjects?: unknown[]
    sales?: unknown[]
  } = {},
) {
  const calls: string[] = []
  const json = (features: unknown[]) =>
    ({
      kind: "json",
      statusCode: 200,
      finalUrl: "https://synthetic.invalid/query",
      payload: { features },
    }) as const
  const salesTransport: PalmBeachPropertySalesHttpClient = {
    async querySubjectByPcn(id) {
      calls.push("subject")
      if (id !== pcn) throw new TypeError("Unexpected synthetic parcel")
      return json(options.subjects ?? [feature(pcn)])
    },
    async querySalesByNeighborhood(area) {
      calls.push("neighborhood")
      if (area !== "SYNTHETIC") throw new TypeError("Unexpected synthetic area")
      return json(
        options.sales ?? [feature(pcn), feature("8".repeat(17)), feature("7".repeat(17), true)],
      )
    },
  }
  return {
    calls,
    ports: {
      asOf: "2026-01-01T12:00:01Z",
      async readParcels() {
        calls.push("parcel")
        return options.parcelRows ?? [parcel]
      },
      async readZoning() {
        calls.push("zoning")
        return options.zoningRow ?? zoning
      },
      async readRule() {
        calls.push("rule")
        return options.ruleRow ?? rule
      },
      async readProgram() {
        calls.push("program")
        return options.programRow ?? program
      },
      salesTransport,
    },
  }
}
