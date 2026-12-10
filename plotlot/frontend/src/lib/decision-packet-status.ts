import { isUuid } from "./identity-screen-contract";

// A private packet review is not authorization to release an acquisition price.
export function parsePacketStatus(raw: unknown, analysisId: string, runId: string) {
  if (!raw || typeof raw !== "object" || Array.isArray(raw)) return null;
  const row = raw as Record<string, unknown>;
  const keys = ["analysis_id", "run_id", "revision", "revision_sha256", "parent_sha256",
    "packet_sha256", "stage", "release_status"];
  if (Object.keys(row).length !== keys.length || !keys.every(k => Object.hasOwn(row, k)) ||
      !isUuid(analysisId) || row.analysis_id !== analysisId ||
      !runId.startsWith("engrun_") || !isUuid(runId.slice(7)) || row.run_id !== runId ||
      typeof row.revision !== "number" || !Number.isSafeInteger(row.revision) || row.revision < 2 ||
      row.release_status !== "blocked" ||
      (row.stage !== "packet-recorded" && row.stage !== "packet-approved") ||
      ![row.revision_sha256, row.parent_sha256, row.packet_sha256].every(
        v => typeof v === "string" && /^[0-9a-f]{64}$/.test(v))) return null;
  return { stage: row.stage, revision: row.revision, release_status: "blocked" } as const;
}
