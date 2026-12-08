import { z } from "zod"
import { countyForLane } from "./support-coordinate.js"

export const MUNICIPALITY_LANES = [
  { county: "miami-dade", municipalityLane: "miami", label: "Miami" },
  {
    county: "miami-dade",
    municipalityLane: "miami-gardens",
    label: "Miami Gardens",
  },
  {
    county: "miami-dade",
    municipalityLane: "unincorporated-miami-dade",
    label: "Unincorporated Miami-Dade",
  },
  {
    county: "broward",
    municipalityLane: "fort-lauderdale",
    label: "Fort Lauderdale",
  },
  { county: "broward", municipalityLane: "miramar", label: "Miramar" },
  { county: "broward", municipalityLane: "hollywood", label: "Hollywood" },
  {
    county: "palm-beach",
    municipalityLane: "west-palm-beach",
    label: "West Palm Beach",
  },
  {
    county: "palm-beach",
    municipalityLane: "boca-raton",
    label: "Boca Raton",
  },
  {
    county: "palm-beach",
    municipalityLane: "unincorporated-palm-beach-loxahatchee",
    label: "Unincorporated Palm Beach/Loxahatchee",
  },
] as const

export const FIVE_COUNTY_CANDIDATE_LANES = [
  ...MUNICIPALITY_LANES,
  { county: "mecklenburg", municipalityLane: "charlotte", label: "Charlotte" },
  { county: "gaston", municipalityLane: "gastonia", label: "Gastonia" },
] as const

export const WORKFLOW_FACT_FAMILIES = [
  {
    workflow: "opportunity-intake",
    factFamilies: ["property-identity", "jurisdiction"],
  },
  {
    workflow: "constraints-and-capacity",
    factFamilies: ["zoning", "development-constraints", "legal-capacity"],
  },
  {
    workflow: "market-underwriting",
    factFamilies: ["land-comps", "finished-resale-comps", "underwriting"],
  },
  {
    workflow: "decision-release",
    factFamilies: ["pricing-readiness", "reviewer-approval"],
  },
] as const

const CountySchema = z.enum(FIVE_COUNTY_CANDIDATE_LANES.map((lane) => lane.county))
const MunicipalityLaneSchema = z.enum(
  FIVE_COUNTY_CANDIDATE_LANES.map((lane) => lane.municipalityLane),
)
const WorkflowSchema = z.enum(WORKFLOW_FACT_FAMILIES.map((entry) => entry.workflow))
const FactFamilySchema = z.enum([
  "property-identity",
  "jurisdiction",
  "zoning",
  "development-constraints",
  "legal-capacity",
  "land-comps",
  "finished-resale-comps",
  "underwriting",
  "pricing-readiness",
  "reviewer-approval",
])

export const SupportLedgerEntrySchema = z
  .object({
    schemaVersion: z.literal("MunicipalitySupportLedgerEntryV1"),
    county: CountySchema,
    municipalityLane: MunicipalityLaneSchema,
    workflow: WorkflowSchema,
    factFamily: FactFamilySchema,
    status: z.enum(["unsupported", "supported"]),
    evidenceReceiptIds: z.array(z.string().min(1)),
  })
  .strict()
  .superRefine((value, context) => {
    if (countyForLane(value.municipalityLane) !== value.county) {
      context.addIssue({ code: "custom", message: "municipality lane does not belong to county" })
    }
    const receiptCount = value.evidenceReceiptIds.length
    if (value.status === "supported" && receiptCount === 0) {
      context.addIssue({
        code: "custom",
        message: "supported entries require evidence receipts",
        path: ["evidenceReceiptIds"],
      })
    }
    if (value.status === "unsupported" && receiptCount !== 0) {
      context.addIssue({
        code: "custom",
        message: "unsupported entries cannot carry promotion receipts",
        path: ["evidenceReceiptIds"],
      })
    }
    if (new Set(value.evidenceReceiptIds).size !== receiptCount) {
      context.addIssue({ code: "custom", message: "duplicate evidence receipt IDs are forbidden" })
    }
  })

export const SupportPromotionRequestSchema = z
  .object({
    schemaVersion: z.literal("SupportPromotionRequestV1"),
    county: CountySchema,
    municipalityLane: MunicipalityLaneSchema,
    workflow: WorkflowSchema,
    factFamily: FactFamilySchema,
    evidenceReceiptIds: z.array(z.string().min(1)).min(1),
  })
  .strict()
  .superRefine((value, context) => {
    if (countyForLane(value.municipalityLane) !== value.county) {
      context.addIssue({ code: "custom", message: "municipality lane does not belong to county" })
    }
    const definition = WORKFLOW_FACT_FAMILIES.find(
      (candidate) => candidate.workflow === value.workflow,
    )
    if (!definition?.factFamilies.some((factFamily) => factFamily === value.factFamily)) {
      context.addIssue({
        code: "custom",
        message: "fact family does not belong to workflow",
        path: ["factFamily"],
      })
    }
    if (new Set(value.evidenceReceiptIds).size !== value.evidenceReceiptIds.length) {
      context.addIssue({ code: "custom", message: "duplicate evidence receipt IDs are forbidden" })
    }
  })

export type SupportLedgerEntry = z.infer<typeof SupportLedgerEntrySchema>
export type SupportPromotionRequest = z.infer<typeof SupportPromotionRequestSchema>

export function buildInitialSupportLedger(
  scope: "legacy" | "five-county-candidates" = "legacy",
): readonly SupportLedgerEntry[] {
  const lanes =
    scope === "five-county-candidates" ? FIVE_COUNTY_CANDIDATE_LANES : MUNICIPALITY_LANES
  return lanes.flatMap((lane) =>
    WORKFLOW_FACT_FAMILIES.flatMap((definition) =>
      definition.factFamilies.map((factFamily) =>
        SupportLedgerEntrySchema.parse({
          schemaVersion: "MunicipalitySupportLedgerEntryV1",
          county: lane.county,
          municipalityLane: lane.municipalityLane,
          workflow: definition.workflow,
          factFamily,
          status: "unsupported",
          evidenceReceiptIds: [],
        }),
      ),
    ),
  )
}

export function parseSupportPromotionRequest(value: unknown): SupportPromotionRequest {
  return SupportPromotionRequestSchema.parse(value)
}
