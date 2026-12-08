import { assertNever } from "@byright/domain"
import ky, { HTTPError, TimeoutError } from "ky"
import { createPalmBeachPropertySalesResult } from "./palm-beach-property-sales-results.js"
import {
  canonicalPalmBeachPcn,
  extractPalmBeachPropertySalesSubject,
} from "./palm-beach-property-sales-subject.js"
import {
  PALM_BEACH_PROPERTY_SALES_LAYER_URL,
  PALM_BEACH_PROPERTY_SALES_OUT_FIELDS,
  PALM_BEACH_PROPERTY_SALES_SOURCE_NAME,
  type PalmBeachPropertySalesClientOptions,
  type PalmBeachPropertySalesHttpClient,
  type PalmBeachPropertySalesHttpClientResult,
  type PalmBeachPropertySalesLookupInput,
  type PalmBeachPropertySalesResult,
  type PalmBeachPropertySalesSubject,
} from "./palm-beach-property-sales-types.js"

type SubjectSalesLookupInput = {
  readonly capturedAt: string
  readonly httpClient: PalmBeachPropertySalesHttpClient
  readonly lookup: PalmBeachPropertySalesLookupInput
  readonly subjectResponse: Extract<
    PalmBeachPropertySalesHttpClientResult,
    { readonly kind: "json" }
  >
}

const defaultMonthsSinceSaleMax = 24
const defaultTimeoutMs = 8_000
const resaleFallbackRadiusMiles = 5

export function createPalmBeachPropertySalesClient(
  options: PalmBeachPropertySalesClientOptions = {},
) {
  const replayCapturedAt = options.capturedAt
  const httpClient =
    options.httpClient ??
    createPalmBeachPropertySalesHttpClient({
      endpointUrl: options.endpointUrl ?? PALM_BEACH_PROPERTY_SALES_LAYER_URL,
      monthsSinceSaleMax: options.monthsSinceSaleMax ?? defaultMonthsSinceSaleMax,
      timeoutMs: options.timeoutMs ?? defaultTimeoutMs,
    })

  return {
    async lookupCompEvidence(
      input: PalmBeachPropertySalesLookupInput,
    ): Promise<PalmBeachPropertySalesResult> {
      const pcn = canonicalPalmBeachPcn(input.parcelId)
      if (pcn === undefined) {
        return { kind: "blocked", reason: "Invalid Palm Beach subject PCN." }
      }
      // Keep identity and search context tied to the request while the provider is in flight.
      const lookup: PalmBeachPropertySalesLookupInput = {
        ...input,
        parcelId: pcn,
        ...(input.expectedSitus === undefined ? {} : { expectedSitus: { ...input.expectedSitus } }),
        ...(input.point === undefined ? {} : { point: { ...input.point } }),
      }
      const subjectResponse = await httpClient.querySubjectByPcn(pcn)
      switch (subjectResponse.kind) {
        case "json":
          return lookupSalesForSubject({
            capturedAt: replayCapturedAt ?? new Date().toISOString(),
            httpClient,
            lookup,
            subjectResponse,
          })
        case "blocked":
        case "failed":
          return transportRejection("subject", subjectResponse)
        default:
          return assertNever(subjectResponse)
      }
    },
  }
}

function createPalmBeachPropertySalesHttpClient(input: {
  readonly endpointUrl: string
  readonly monthsSinceSaleMax: number
  readonly timeoutMs: number
}): PalmBeachPropertySalesHttpClient {
  const http = ky.create({ timeout: input.timeoutMs, retry: { limit: 0 } })
  return {
    async querySubjectByPcn(pcn) {
      return queryPalmBeachSalesLayer(http, input, `PARID='${pcn}' OR PARCEL_NUMBER='${pcn}'`)
    },
    async querySalesByNeighborhood(neighborhood) {
      return queryPalmBeachSalesLayer(
        http,
        input,
        `NBHD='${escapeArcgisSqlText(neighborhood)}' AND PRICE > 100 AND MONTHS_SINCE_SALE <= ${input.monthsSinceSaleMax}`,
      )
    },
    async querySalesNearPoint(point, radiusMiles) {
      return queryPalmBeachSalesLayer(
        http,
        input,
        `PRICE > 100 AND MONTHS_SINCE_SALE <= ${input.monthsSinceSaleMax}`,
        { point, radiusMiles },
      )
    },
  }
}

async function lookupSalesForSubject(
  input: SubjectSalesLookupInput,
): Promise<PalmBeachPropertySalesResult> {
  const subject = extractPalmBeachPropertySalesSubject(
    input.lookup.parcelId,
    input.subjectResponse,
    input.lookup.expectedSitus,
  )
  switch (subject.kind) {
    case "found":
      break
    case "blocked":
      return subject
    default:
      return assertNever(subject)
  }
  const salesResponse = await input.httpClient.querySalesByNeighborhood(subject.neighborhood)
  switch (salesResponse.kind) {
    case "json":
      return useSpatialResaleFallback({
        capturedAt: input.capturedAt,
        httpClient: input.httpClient,
        lookup: input.lookup,
        neighborhoodResult: createPalmBeachPropertySalesResult({
          capturedAt: input.capturedAt,
          lookup: input.lookup,
          response: salesResponse,
          subject,
        }),
        subject,
      })
    case "blocked":
    case "failed":
      return transportRejection("sales", salesResponse)
    default:
      return assertNever(salesResponse)
  }
}

function transportRejection(
  stage: "subject" | "sales",
  response: Exclude<PalmBeachPropertySalesHttpClientResult, { readonly kind: "json" }>,
): Extract<PalmBeachPropertySalesResult, { readonly kind: "blocked" }> {
  const status = response.kind === "blocked" ? response.statusCode : undefined
  const suffix =
    status !== undefined && Number.isInteger(status) && status >= 100 && status <= 599
      ? ` (HTTP ${status})`
      : ""
  return {
    kind: "blocked",
    reason: `${PALM_BEACH_PROPERTY_SALES_SOURCE_NAME} ${stage} request ${response.kind}${suffix}.`,
  }
}

async function queryPalmBeachSalesLayer(
  http: ReturnType<typeof ky.create>,
  input: { readonly endpointUrl: string; readonly timeoutMs: number },
  where: string,
  spatial?: {
    readonly point: { readonly latitude: number; readonly longitude: number }
    readonly radiusMiles: number
  },
) {
  try {
    const response = await http.get(`${input.endpointUrl}/query`, {
      searchParams: {
        where,
        outFields: PALM_BEACH_PROPERTY_SALES_OUT_FIELDS.join(","),
        orderByFields: "SALE_DATE DESC",
        returnGeometry: "false",
        f: "json",
        ...(spatial === undefined
          ? {}
          : {
              geometry: `${spatial.point.longitude},${spatial.point.latitude}`,
              geometryType: "esriGeometryPoint",
              inSR: "4326",
              spatialRel: "esriSpatialRelIntersects",
              distance: String(spatial.radiusMiles),
              units: "esriSRUnit_StatuteMile",
            }),
      },
    })
    return {
      kind: "json",
      statusCode: response.status,
      finalUrl: response.url,
      payload: await response.json<unknown>(),
    } as const
  } catch (error) {
    if (error instanceof HTTPError) {
      return {
        kind: "blocked",
        reason: `HTTP ${error.response.status}`,
        statusCode: error.response.status,
      } as const
    }
    if (error instanceof TimeoutError) {
      return { kind: "failed", reason: `Timed out after ${input.timeoutMs} ms` } as const
    }
    if (error instanceof Error) {
      return { kind: "failed", reason: error.message } as const
    }
    throw error
  }
}

async function useSpatialResaleFallback(input: {
  readonly capturedAt: string
  readonly httpClient: PalmBeachPropertySalesHttpClient
  readonly lookup: PalmBeachPropertySalesLookupInput
  readonly neighborhoodResult: PalmBeachPropertySalesResult
  readonly subject: Extract<PalmBeachPropertySalesSubject, { readonly kind: "found" }>
}): Promise<PalmBeachPropertySalesResult> {
  if (
    input.lookup.purpose !== "resale-comps" ||
    (input.lookup.maxAllowedUnits ?? 1) <= 1 ||
    input.lookup.point === undefined ||
    input.httpClient.querySalesNearPoint === undefined ||
    hasProductMatch(input.neighborhoodResult)
  ) {
    return input.neighborhoodResult
  }
  const response = await input.httpClient.querySalesNearPoint(
    input.lookup.point,
    resaleFallbackRadiusMiles,
  )
  if (response.kind !== "json") {
    return input.neighborhoodResult
  }
  const spatialResult = createPalmBeachPropertySalesResult({
    capturedAt: input.capturedAt,
    locationBasis: "radius",
    lookup: input.lookup,
    response,
    subject: input.subject,
  })
  return hasProductMatch(spatialResult) ? spatialResult : input.neighborhoodResult
}

function hasProductMatch(result: PalmBeachPropertySalesResult): boolean {
  return (
    result.kind === "found" && result.comps.some((comp) => comp.similarity?.productType === "match")
  )
}

function escapeArcgisSqlText(value: string): string {
  return value.replaceAll("'", "''")
}
