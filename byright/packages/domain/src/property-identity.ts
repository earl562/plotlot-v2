import { z } from "zod"
import { EvidenceIdSchema, JurisdictionSchema } from "./schemas.js"

export const SubmittedPropertyReferenceSchema = z
  .object({
    address: z.string().trim().min(1).nullable(),
    parcelId: z.string().trim().min(1).nullable(),
    county: z.string().trim().min(1).nullable(),
    sourceList: z.string().trim().min(1),
  })
  .refine((value) => value.address !== null || value.parcelId !== null, {
    message: "An address or parcel identifier is required.",
  })

export const ResolvedPropertyIdentitySchema = z.object({
  canonicalAddress: z.string().trim().min(1),
  parcelId: z.string().trim().min(1),
  jurisdiction: JurisdictionSchema,
  lotAreaSquareFeet: z.number().positive(),
  point: z
    .object({
      latitude: z.number(),
      longitude: z.number(),
    })
    .nullable(),
})

export const PropertyIdentityConflictSchema = z.object({
  kind: z.enum(["address-mismatch", "parcel-id-mismatch", "county-mismatch"]),
  submittedValue: z.string().min(1),
  sourceValue: z.string().min(1),
})

export const PropertyIdentityResolutionSchema = z.discriminatedUnion("kind", [
  z
    .object({
      kind: z.literal("resolved"),
      submitted: SubmittedPropertyReferenceSchema,
      identity: ResolvedPropertyIdentitySchema,
      evidenceIds: z.array(EvidenceIdSchema).min(1),
    })
    .strict(),
  z
    .object({
      kind: z.literal("review-required"),
      submitted: SubmittedPropertyReferenceSchema,
      conflicts: z.array(PropertyIdentityConflictSchema).min(1),
      evidenceIds: z.array(EvidenceIdSchema),
    })
    .strict(),
  z
    .object({
      kind: z.literal("blocked"),
      submitted: SubmittedPropertyReferenceSchema,
      reason: z.string().min(1),
      evidenceIds: z.array(EvidenceIdSchema),
    })
    .strict(),
])

export type SubmittedPropertyReference = z.infer<typeof SubmittedPropertyReferenceSchema>
export type ResolvedPropertyIdentity = z.infer<typeof ResolvedPropertyIdentitySchema>
export type PropertyIdentityConflict = z.infer<typeof PropertyIdentityConflictSchema>
export type PropertyIdentityResolution = z.infer<typeof PropertyIdentityResolutionSchema>
