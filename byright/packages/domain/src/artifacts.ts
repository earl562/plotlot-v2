import { z } from "zod"
import { PermissionClassSchema, TrustLabelSchema } from "./schemas.js"

export const ArtifactSectionSchema = z.object({
  heading: z.string().min(1),
  body: z.string().min(1),
})

export const MemoArtifactSchema = z.object({
  title: z.string().min(1),
  summary: z.string().min(1),
  exportFilename: z.string().min(1),
  markdown: z.string().min(1),
  sections: z.array(ArtifactSectionSchema).min(1),
  trustLabel: TrustLabelSchema,
  permission: PermissionClassSchema,
  draftOnly: z.boolean(),
})

export const FinancingPackageArtifactSchema = z.object({
  title: z.string().min(1),
  summary: z.string().min(1),
  exportFilename: z.string().min(1),
  markdown: z.string().min(1),
  requiredDocuments: z.array(z.string().min(1)).min(1),
  sections: z.array(ArtifactSectionSchema).min(1),
  trustLabel: TrustLabelSchema,
  permission: PermissionClassSchema,
  draftOnly: z.boolean(),
})

export type ArtifactSection = z.infer<typeof ArtifactSectionSchema>
export type MemoArtifact = z.infer<typeof MemoArtifactSchema>
export type FinancingPackageArtifact = z.infer<typeof FinancingPackageArtifactSchema>
