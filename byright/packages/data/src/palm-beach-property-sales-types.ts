import type { Comp, EvidenceSnapshot } from "@byright/domain"
import { z } from "zod"
import { PALM_BEACH_PARCEL_LAYER_URL } from "./palm-beach-parcel-types.js"

export const PALM_BEACH_PROPERTY_SALES_LAYER_URL = PALM_BEACH_PARCEL_LAYER_URL
export const PALM_BEACH_PROPERTY_SALES_SOURCE_NAME =
  "Palm Beach Parcels and Property Details WebMercator"
export const PALM_BEACH_PROPERTY_SALES_OUT_FIELDS = [
  "PARID",
  "PARCEL_NUMBER",
  "SITE_ADDR_STR",
  "MUNICIPALITY",
  "NBHD",
  "ACRES",
  "SALE_DATE",
  "PRICE",
  "PROPERTY_USE",
  "YRBLT",
  "LAND_MARKET",
  "IMPRV_MRKT",
  "MONTHS_SINCE_SALE",
] as const

const NullableTextSchema = z.string().nullable()
const YearBuiltSchema = z.union([z.string(), z.number(), z.null()])

export const PalmBeachPropertySaleAttributeSchema = z.object({
  PARID: z.string().min(1),
  SITE_ADDR_STR: z.string().min(1),
  MUNICIPALITY: NullableTextSchema,
  NBHD: z.string().min(1),
  ACRES: z.number().positive(),
  SALE_DATE: z.union([z.string().min(1), z.number()]),
  PRICE: z.number().positive(),
  PROPERTY_USE: z.string().min(1),
  YRBLT: YearBuiltSchema,
  LAND_MARKET: z.number().nonnegative(),
  IMPRV_MRKT: z.number().nonnegative(),
  MONTHS_SINCE_SALE: z.number().nonnegative(),
})

export const PalmBeachPropertySalesResponseSchema = z.object({
  features: z.array(z.object({ attributes: z.unknown() })),
  error: z.never().optional(),
  exceededTransferLimit: z.boolean().optional(),
})

export type PalmBeachPropertySaleAttributes = z.infer<typeof PalmBeachPropertySaleAttributeSchema>

export type PalmBeachPropertySalesPurpose = "land-comps" | "resale-comps"

// Discovery only. This source does not identify a deed event or establish its at-sale product.
export type DiscoveryPage = Readonly<{
  continuation: "terminal" | "more" | "unknown"
  rows: readonly Readonly<{
    status: "malformed" | "subject" | "current-use-mismatch" | "candidate"
    parcelId: string | null
    saleDate: string | null
    priceCents: number | null
  }>[]
}>

export type PalmBeachSalesSitus = {
  readonly street: string
  readonly municipality: string
}

export type PalmBeachSalesSubjectCode = "sales-subject-ambiguous" | "sales-subject-conflict"

export type PalmBeachPropertySalesLookupInput = {
  readonly address: string
  readonly parcelId: string
  readonly expectedSitus?: PalmBeachSalesSitus
  readonly existingUse?: string
  readonly lotAreaSquareFeet?: number
  readonly maxAllowedUnits?: number
  readonly point?: { readonly latitude: number; readonly longitude: number }
  readonly purpose: PalmBeachPropertySalesPurpose
}

export type PalmBeachPropertySalesResult =
  | {
      readonly kind: "found"
      readonly sourceName: string
      /** Discovery hint for bounded spatial fallback; not the product at sale. */
      readonly hasCurrentMultiUnitUse: boolean
      readonly evidence: EvidenceSnapshot
      readonly comps: readonly Comp[]
      readonly discovery?: DiscoveryPage
    }
  | {
      readonly kind: "blocked"
      readonly code?: PalmBeachSalesSubjectCode
      readonly reason: string
      readonly discovery?: DiscoveryPage
    }

export type PalmBeachPropertySalesHttpClientResult =
  | {
      readonly kind: "json"
      readonly statusCode: number
      readonly finalUrl: string
      readonly payload: unknown
    }
  | {
      readonly kind: "blocked"
      readonly reason: string
      readonly statusCode?: number
    }
  | {
      readonly kind: "failed"
      readonly reason: string
    }

export type PalmBeachPropertySalesHttpClient = {
  readonly querySubjectByPcn: (pcn: string) => Promise<PalmBeachPropertySalesHttpClientResult>
  readonly querySalesByNeighborhood: (
    neighborhood: string,
  ) => Promise<PalmBeachPropertySalesHttpClientResult>
  readonly querySalesNearPoint?: (
    point: { readonly latitude: number; readonly longitude: number },
    radiusMiles: number,
  ) => Promise<PalmBeachPropertySalesHttpClientResult>
}

export type PalmBeachPropertySalesClientOptions = {
  readonly capturedAt?: string
  readonly endpointUrl?: string
  readonly httpClient?: PalmBeachPropertySalesHttpClient
  readonly monthsSinceSaleMax?: number
  readonly timeoutMs?: number
}

export type PalmBeachPropertySalesSubject =
  | {
      readonly kind: "found"
      readonly neighborhood: string
      readonly parcelId: string
    }
  | {
      readonly kind: "blocked"
      readonly code?: PalmBeachSalesSubjectCode
      readonly reason: string
    }
