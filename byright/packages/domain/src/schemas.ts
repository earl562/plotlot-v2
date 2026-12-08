import { z } from "zod"
import {
  AGENT_NAMES,
  LEAD_SOURCE_TYPES,
  LEAD_STAGES,
  LEAD_STATUSES,
  MOTIVATION_SIGNALS,
  OFFER_STRATEGY_KINDS,
  PERMISSION_CLASSES,
  STATE_CODES,
  SUPPORTED_COUNTIES,
  TRUST_LABELS,
} from "./constants.js"

export const LeadIdSchema = z.string().min(1).brand<"LeadId">()
export const RunIdSchema = z.string().min(1).brand<"RunId">()
export const EvidenceIdSchema = z.string().min(1).brand<"EvidenceId">()

export const CountySchema = z.enum(SUPPORTED_COUNTIES)
export const StateCodeSchema = z.enum(STATE_CODES)
export const LeadStatusSchema = z.enum(LEAD_STATUSES)
export const LeadStageSchema = z.enum(LEAD_STAGES)
export const TrustLabelSchema = z.enum(TRUST_LABELS)
export const PermissionClassSchema = z.enum(PERMISSION_CLASSES)
export const AgentNameSchema = z.enum(AGENT_NAMES)

export const MoneySchema = z.object({
  amount: z.number().int().nonnegative(),
  currency: z.literal("USD"),
})

export const LeadSourceSchema = z.object({
  id: z.string().min(1),
  type: z.enum(LEAD_SOURCE_TYPES),
  label: z.string().min(1),
})

export const SellerProfileSchema = z.object({
  name: z.string().min(1),
  profile: z.string().min(1),
  motivationSignals: z.array(z.enum(MOTIVATION_SIGNALS)),
})

export const LeadSchema = z.object({
  id: LeadIdSchema,
  address: z.string().min(1),
  county: CountySchema,
  source: LeadSourceSchema,
  status: LeadStatusSchema,
  stage: LeadStageSchema,
  seller: SellerProfileSchema,
})

export const JurisdictionSchema = z.object({
  county: CountySchema,
  municipality: z.string().min(1),
  state: StateCodeSchema,
})

export const ParcelIdentitySchema = z.object({
  parcelId: z.string().min(1),
  address: z.string().min(1),
  jurisdiction: JurisdictionSchema,
})

export const PropertyInformationSchema = z
  .object({
    owner: z.string().min(1),
    yearBuilt: z.number().int().min(1800).nullable(),
    assessedLandValue: MoneySchema.optional(),
    assessedImprovementValue: MoneySchema.optional(),
    assessedTotalValue: MoneySchema.optional(),
    existingUse: z.string().min(1),
    lotAreaSquareFeet: z.number().positive(),
  })
  .refine(
    (value) =>
      value.assessedLandValue !== undefined ||
      value.assessedImprovementValue !== undefined ||
      value.assessedTotalValue !== undefined,
    { message: "At least one assessed value is required." },
  )

export const ZoningFactsSchema = z.object({
  district: z.string().min(1),
  overlay: z.string().min(1),
  byRightUse: z.string().min(1),
  minimumLotAreaPerUnit: z.number().positive(),
})

export const SetbacksSchema = z.object({
  frontFeet: z.number().nonnegative(),
  sideFeet: z.number().nonnegative(),
  rearFeet: z.number().nonnegative(),
})

export const LotDimensionsSchema = z.object({
  widthFeet: z.number().positive(),
  depthFeet: z.number().positive(),
  frontageFeet: z.number().positive(),
  areaSquareFeet: z.number().positive(),
  shape: z.string().min(1),
})

export const FloodZoneSchema = z.object({
  code: z.string().min(1),
  label: z.string().min(1),
  requiresReview: z.boolean(),
})

export const DevelopmentConstraintsSchema = z.object({
  items: z.array(z.string().min(1)),
  reviewItems: z.array(z.string().min(1)),
})

export const DevelopmentScenarioSchema = z.object({
  name: z.string().min(1),
  unitCount: z.number().int().positive(),
  productType: z.string().min(1),
  summary: z.string().min(1),
})

export const CompSimilaritySchema = z.object({
  location: z.enum([
    "same-subdivision",
    "same-neighborhood",
    "same-city",
    "same-county",
    "unknown",
  ]),
  productType: z.enum(["match", "compatible", "unknown", "mismatch"]),
  zoning: z.enum(["match", "compatible", "unknown", "mismatch"]),
  visualEvidence: z.enum(["available", "unavailable", "not-required"]),
})

export const CompSchema = z.object({
  id: z.string().min(1),
  lane: z.enum(["land", "resale"]),
  address: z.string().min(1),
  source: z.string().min(1),
  sourceUrl: z.string().url(),
  retrievedAt: z.string().datetime(),
  radiusMiles: z.number().positive().optional(),
  status: z.string().min(1),
  price: MoneySchema,
  saleDate: z.string().min(1),
  assetType: z.string().min(1),
  lotAreaSquareFeet: z.number().positive().optional(),
  confidence: z.enum(["high", "medium", "review"]),
  score: z.number().min(0).max(100),
  includeReason: z.string().min(1),
  similarity: CompSimilaritySchema.optional(),
})

export const AcquisitionTaskSchema = z.object({
  id: z.string().min(1),
  title: z.string().min(1),
  category: z.enum([
    "research",
    "outreach",
    "follow-up",
    "offer-prep",
    "contract-review",
    "financing-prep",
    "document-collection",
  ]),
  status: z.enum(["open", "blocked", "done"]),
  permission: PermissionClassSchema,
})

export const AcquisitionScoreSchema = z.object({
  feasibility: z.number().min(0).max(100),
  compStrength: z.number().min(0).max(100),
  pricingGap: z.number().min(0).max(100),
  sourceQuality: z.number().min(0).max(100),
  sellerFlexibility: z.number().min(0).max(100),
  risk: z.number().min(0).max(100),
  hiddenOptionality: z.number().min(0).max(100),
  total: z.number().min(0).max(100),
})

export const NextActionSchema = z.discriminatedUnion("kind", [
  z.object({ kind: z.literal("research-more"), label: z.string().min(1) }),
  z.object({ kind: z.literal("prepare-offer"), label: z.string().min(1) }),
  z.object({ kind: z.literal("walk-away"), label: z.string().min(1) }),
])

export const OfferStrategySchema = z.object({
  kind: z.enum(OFFER_STRATEGY_KINDS),
  title: z.string().min(1),
  summary: z.string().min(1),
  draftOnly: z.boolean(),
  permission: PermissionClassSchema,
})

export const EvidenceSnapshotSchema = z.object({
  id: EvidenceIdSchema,
  title: z.string().min(1),
  sourceName: z.string().min(1),
  sourceUrl: z.string().url(),
  sourceMode: z.enum(["fixture", "live", "calculated"]),
  trustLabel: TrustLabelSchema,
  capturedAt: z.string().datetime(),
  excerpt: z.string().min(1),
})

export const RunEventSchema = z.object({
  sequence: z.number().int().positive(),
  agent: AgentNameSchema,
  type: z.string().min(1),
  message: z.string().min(1),
})

export const RunStateSchema = z.object({
  id: RunIdSchema,
  leadId: LeadIdSchema,
  status: z.enum(["running", "completed", "blocked"]),
  startedAt: z.string().datetime(),
  events: z.array(RunEventSchema),
})

export type Lead = z.infer<typeof LeadSchema>
export type EvidenceId = z.infer<typeof EvidenceIdSchema>
export type County = z.infer<typeof CountySchema>
export type LeadStatus = z.infer<typeof LeadStatusSchema>
export type StateCode = z.infer<typeof StateCodeSchema>
export type Money = z.infer<typeof MoneySchema>
export type ParcelIdentity = z.infer<typeof ParcelIdentitySchema>
export type PropertyInformation = z.infer<typeof PropertyInformationSchema>
export type ZoningFacts = z.infer<typeof ZoningFactsSchema>
export type Setbacks = z.infer<typeof SetbacksSchema>
export type LotDimensions = z.infer<typeof LotDimensionsSchema>
export type FloodZone = z.infer<typeof FloodZoneSchema>
export type DevelopmentConstraints = z.infer<typeof DevelopmentConstraintsSchema>
export type DevelopmentScenario = z.infer<typeof DevelopmentScenarioSchema>
export type Comp = z.infer<typeof CompSchema>
export type AcquisitionTask = z.infer<typeof AcquisitionTaskSchema>
export type AcquisitionScore = z.infer<typeof AcquisitionScoreSchema>
export type NextAction = z.infer<typeof NextActionSchema>
export type EvidenceSnapshot = z.infer<typeof EvidenceSnapshotSchema>
export type RunEvent = z.infer<typeof RunEventSchema>
export type RunState = z.infer<typeof RunStateSchema>
export type PermissionClass = z.infer<typeof PermissionClassSchema>
export type OfferStrategy = z.infer<typeof OfferStrategySchema>
