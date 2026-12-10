import { createHash } from "node:crypto"
import { z } from "zod"

export const palmBeachParcelSource = "pbc-county-gis-parcels-layer0-v1" as const
export const parcelAttemptSchema = z
  .strictObject({
    source: z.literal(palmBeachParcelSource),
    mode: z.enum(["disabled", "synthetic", "live"]),
    capturedAt: z.iso.datetime(),
    outcome: z.enum([
      "not-attempted",
      "observed",
      "identity-unavailable",
      "identity-ambiguous",
      "identity-conflict",
    ]),
    contentSha256: z
      .string()
      .regex(/^[0-9a-f]{64}$/)
      .nullable(),
  })
  .refine(
    (a) =>
      (a.mode !== "disabled" || a.outcome === "not-attempted") &&
      (a.outcome === "observed") === (a.contentSha256 !== null),
  )
export type ParcelAttempt = Readonly<z.infer<typeof parcelAttemptSchema>>

export function attemptDigest(binding: readonly (string | number)[], attempt: ParcelAttempt) {
  return createHash("sha256")
    .update(JSON.stringify(["parcel-attempt-v1", ...binding, attempt]))
    .digest("hex")
}
