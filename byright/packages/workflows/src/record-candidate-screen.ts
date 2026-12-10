import type { OpportunityCommandV1 } from "@byright/contracts"
import {
  CandidateStoreError,
  parseScreenAppend,
  type CandidateScreenStore,
  type ScreenAppend,
} from "@byright/data/candidate-screen-store"
import {
  analyzeDevelopmentOpportunity,
  type DevelopmentOpportunityDependencies,
} from "./development-opportunity.js"

// Internal orchestration, not authentication or host-command idempotency. The caller supplies
// separately authorized scope and allocates the engine run; the host run is a distinct binding.
export function boundScreenOperation(input: {
  readonly command: OpportunityCommandV1
  readonly operation: ScreenAppend
}) {
  const op = parseScreenAppend(input.operation)
  const command = input.command
  if (
    command?.actor?.actor_id !== op.actorId ||
    command.actor.tenant_id !== op.tenantId ||
    command.host?.tenant_id !== op.tenantId ||
    command.host.workspace_id !== op.workspaceId ||
    command.host.host_analysis_id !== op.analysisId ||
    command.host.host_run_id !== op.hostRunId ||
    command.host.idempotency_key !== op.idempotencyKey
  )
    throw new CandidateStoreError("invalid-input")
  return op
}

export async function recordCandidateScreen(
  input: { readonly command: OpportunityCommandV1; readonly operation: ScreenAppend },
  observations: DevelopmentOpportunityDependencies,
  store: Pick<CandidateScreenStore, "append">,
) {
  const op = boundScreenOperation(input)
  const screen = await analyzeDevelopmentOpportunity(input.command, observations)
  if (screen.code === "command-invalid") throw new CandidateStoreError("invalid-input")
  return store.append(op, screen)
}
