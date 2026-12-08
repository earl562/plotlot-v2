import { z } from "zod"
import { SOURCE_PURPOSES, SUPPORT_GATE_KEYS } from "./constants.js"
import { CountySchema, EvidenceIdSchema, TrustLabelSchema } from "./schemas.js"

export const SourcePurposeSchema = z.enum(SOURCE_PURPOSES)

export const SourceRegistryEntrySchema = z.object({
  id: z.string().min(1),
  county: CountySchema,
  purpose: SourcePurposeSchema,
  name: z.string().min(1),
  url: z.string().url(),
  access: z.enum(["official", "public", "fixture", "review"]),
  trustLabel: TrustLabelSchema,
  notes: z.string().min(1),
})

export const SupportGateKeySchema = z.enum(SUPPORT_GATE_KEYS)
export const SupportGateCheckStatusSchema = z.enum(["passed", "blocked", "failed"])

export const SupportGateCheckSchema = z.object({
  key: SupportGateKeySchema,
  label: z.string().min(1),
  status: SupportGateCheckStatusSchema,
  sourceName: z.string().min(1),
  sourceUrl: z.string().url(),
  evidenceId: EvidenceIdSchema.optional(),
  partialLiveProof: z.literal(true).optional(),
  trustLabel: TrustLabelSchema,
  note: z.string().min(1),
})

export const SupportGateResultSchema = z.object({
  county: CountySchema,
  status: z.enum(["supported", "blocked", "failed"]),
  checkedAt: z.string().datetime(),
  checks: z.array(SupportGateCheckSchema).min(1),
})

export type SourcePurpose = z.infer<typeof SourcePurposeSchema>
export type SourceRegistryEntry = z.infer<typeof SourceRegistryEntrySchema>
export type SupportGateKey = z.infer<typeof SupportGateKeySchema>
export type SupportGateCheck = z.infer<typeof SupportGateCheckSchema>
export type SupportGateResult = z.infer<typeof SupportGateResultSchema>
