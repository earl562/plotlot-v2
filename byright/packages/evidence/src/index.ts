import { type EvidenceSnapshot, EvidenceSnapshotSchema } from "@byright/domain"

type EvidenceInput = {
  readonly id: string
  readonly title: string
  readonly sourceName: string
  readonly sourceUrl: string
  readonly sourceMode: "fixture" | "live" | "calculated"
  readonly trustLabel: "fixture" | "live" | "calculated" | "review"
  readonly capturedAt: string
  readonly excerpt: string
}

export function createEvidenceSnapshot(input: EvidenceInput): EvidenceSnapshot {
  return EvidenceSnapshotSchema.parse(input)
}
