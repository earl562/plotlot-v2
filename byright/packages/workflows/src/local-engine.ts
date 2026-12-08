import {
  observePalmBeachParcel,
  palmBeachParcelSource,
  type ParcelAttempt,
  type ParcelSource,
} from "@byright/data"
import {
  CandidateStoreError,
  type CandidateScreenStore,
} from "@byright/data/candidate-screen-store"
import type { parseLocalInvocation } from "./local-invocation.js"
import { recordCandidateScreen } from "./record-candidate-screen.js"

export async function runLocalEngine(
  input: ReturnType<typeof parseLocalInvocation>,
  store: CandidateScreenStore,
  source: ParcelSource,
) {
  if (input.op === "read") {
    const row = await store.read(input.scope, input.revision)
    return row ? { ok: true, ...row } : ({ ok: false, code: "not-found" } as const)
  }
  const { append, command } = input
  const scope = {
    tenantId: append.tenantId,
    workspaceId: append.workspaceId,
    analysisId: append.analysisId,
    runId: append.runId,
  }
  // The codec checked the host binding. Check the restricted storage context and revision
  // before observing; a store failure must not be downgraded to a missing parcel response.
  if (await store.read(scope, append.expectedRevision + 1))
    throw new CandidateStoreError("stale-revision")
  if (append.expectedRevision > 0 && !(await store.read(scope, append.expectedRevision)))
    throw new CandidateStoreError("stale-revision")
  let attempt: ParcelAttempt | undefined
  const unavailable = async (): Promise<never> => {
    throw new CandidateStoreError("invalid-input")
  }
  const receipt = await recordCandidateScreen(
    { operation: append, command },
    {
      asOf: new Date().toISOString(),
      async readParcels(key) {
        const result = await observePalmBeachParcel(
          key,
          source,
          Date.parse(command.host.deadline_at),
        )
        attempt = result.attempt
        return result.status === "observed" ? [result.parcel] : { code: result.status }
      },
      readZoning: unavailable,
      readRule: unavailable,
      readProgram: unavailable,
      salesTransport: { querySubjectByPcn: unavailable, querySalesByNeighborhood: unavailable },
    },
    {
      async append(operation, screen) {
        if (screen.stages.identity === "completed" && attempt?.outcome !== "observed")
          throw new CandidateStoreError("integrity-failed")
        // Unsupported counties have no PBC attempt; invalid PCN short-circuits the workflow
        // before calling the reader. Never manufacture an observed/received source result.
        const audit =
          attempt ??
          (screen.trace.includes("identity")
            ? {
                source: palmBeachParcelSource,
                mode: source.mode,
                outcome: "not-attempted" as const,
                contentSha256: null,
                capturedAt: new Date().toISOString(),
              }
            : undefined)
        return store.append(operation, screen, audit)
      },
    },
  )
  const stored = await store.read(scope, receipt.revision)
  if (!stored || stored.payloadSha256 !== receipt.payloadSha256)
    throw new CandidateStoreError("integrity-failed")
  return { ok: true, ...stored } as const
}
