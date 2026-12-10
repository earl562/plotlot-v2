import { createHash } from "node:crypto"
import ky from "ky"
import { z } from "zod"
import { PALM_BEACH_PARCEL_LAYER_URL } from "./palm-beach-parcel-types.js"
import { palmBeachParcelSource as source, type ParcelAttempt } from "./parcel-attempt.js"
import { canonicalPalmBeachPcn } from "./palm-beach-property-sales-subject.js"
import { parseUniqueJson } from "./unique-json.js"

const maxBytes = 32_768
const attributes = z.strictObject({
  PARID: z.string(),
  PARCEL_NUMBER: z.string(),
  SITE_ADDR_STR: z.string().trim().min(1).max(121),
  MUNICIPALITY: z.string().trim().min(1).max(40),
  ACRES: z
    .number()
    .positive()
    .max(1_000_000_000 / 43_560),
})
const responseSchema = z.object({
  features: z.array(z.unknown()),
  exceededTransferLimit: z.literal(false).optional(),
  error: z.never().optional(),
})
const featureSchema = z.object({ attributes })
export type ParcelSource =
  | { readonly mode: "live" | "disabled" }
  | { readonly mode: "synthetic"; readonly fetch: typeof fetch }
type IdentityKey = { readonly parcelId: string; readonly municipality: string }
const municipality = (city: string) => city.trim().replaceAll(/\s+/g, " ").toUpperCase()

// ArcGIS metadata is not parcel evidence. Preserve the actual capture instant, parser/source
// version and content binding on the observation, without retaining or exporting raw responses.
export async function observePalmBeachParcel(
  key: IdentityKey,
  config: ParcelSource,
  deadline = Date.now() + 4000,
) {
  const attempt = (
    outcome: ParcelAttempt["outcome"],
    contentSha256: string | null = null,
  ): ParcelAttempt => ({
    source,
    mode: config.mode,
    capturedAt: new Date().toISOString(),
    outcome,
    contentSha256,
  })
  const blocked = (status: "identity-unavailable" | "identity-conflict" | "identity-ambiguous") =>
    ({ status, attempt: attempt(status) }) as const
  const pcn = canonicalPalmBeachPcn(key.parcelId)
  const budget = Math.min(4000, deadline - Date.now())
  if (!pcn || config.mode === "disabled" || budget <= 0)
    return { status: "identity-unavailable", attempt: attempt("not-attempted") } as const
  try {
    const response = await ky.get(`${PALM_BEACH_PARCEL_LAYER_URL}/query`, {
      searchParams: {
        where: `PARID='${pcn}'`,
        outFields: Object.keys(attributes.shape).join(","),
        returnGeometry: "false",
        resultRecordCount: "2",
        f: "json",
      },
      redirect: "error",
      retry: 0,
      timeout: budget,
      signal: AbortSignal.timeout(budget),
      throwHttpErrors: false,
      ...(config.mode === "synthetic" ? { fetch: config.fetch } : {}),
    })
    if (!response.ok || !response.body) {
      await response.body?.cancel()
      return blocked("identity-unavailable")
    }
    const reader = response.body.getReader()
    const chunks: Uint8Array[] = []
    let length = 0
    try {
      for (;;) {
        const chunk = await reader.read()
        if (chunk.done) break
        length += chunk.value.byteLength
        if (length > maxBytes) {
          await reader.cancel()
          return blocked("identity-unavailable")
        }
        chunks.push(chunk.value)
      }
    } finally {
      reader.releaseLock()
    }
    const parsed = responseSchema.safeParse(parseUniqueJson(Buffer.concat(chunks, length)))
    if (!parsed.success || parsed.data.features.length === 0) return blocked("identity-unavailable")
    if (parsed.data.features.length !== 1) return blocked("identity-ambiguous")
    const feature = featureSchema.safeParse(parsed.data.features[0])
    if (!feature.success) return blocked("identity-unavailable")
    const row = feature.data.attributes
    if (
      canonicalPalmBeachPcn(row.PARID) !== pcn ||
      canonicalPalmBeachPcn(row.PARCEL_NUMBER) !== pcn ||
      municipality(row.MUNICIPALITY) !== municipality(key.municipality)
    )
      return blocked("identity-conflict")
    const contentSha256 = createHash("sha256").update(JSON.stringify(row)).digest("hex")
    const capture = attempt("observed", contentSha256)
    const evidenceId = "sha256:" + contentSha256
    return {
      status: "observed",
      attempt: capture,
      parcel: {
        county: "palm-beach",
        state: "FL",
        municipality: row.MUNICIPALITY,
        parcelId: pcn,
        address: `${row.SITE_ADDR_STR}, ${row.MUNICIPALITY}, FL`,
        lotAreaSquareFeet: row.ACRES * 43_560,
        evidenceId,
      },
    } as const
  } catch (error) {
    if (error instanceof Error) return blocked("identity-unavailable")
    throw error
  }
}
