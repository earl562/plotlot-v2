import type {
  CancelRunCommandV1,
  EngineRevisionProjectionV1,
  EngineRunProjectionV1,
  EventPageV1,
  EvidencePageV1,
  OpportunityAcceptedV1,
  OpportunityCommandV1,
  ReplayRunCommandV1,
  ReportProjectionV1,
} from "./types.js"

export type ProtocolRequest = {
  readonly method: "GET" | "POST"
  readonly path: string
  readonly body?: unknown
  readonly pathParameters?: Readonly<Record<string, string>>
  readonly query?: Readonly<Record<string, string | number>>
}

export interface ProtocolTransport {
  request<TResponse>(request: ProtocolRequest): Promise<TResponse>
}

export class PlotLotProtocolClient {
  constructor(private readonly transport: ProtocolTransport) {}

  createOpportunity(body: OpportunityCommandV1): Promise<OpportunityAcceptedV1> {
    return this.transport.request<OpportunityAcceptedV1>({
      method: "POST",
      path: "/api/v1/engine/opportunities",
      body,
    })
  }

  getRun(
    pathParameters: Readonly<{ readonly engine_run_id: string }>,
  ): Promise<EngineRunProjectionV1> {
    return this.transport.request<EngineRunProjectionV1>({
      method: "GET",
      path: "/api/v1/engine/runs/{engine_run_id}",
      pathParameters,
    })
  }

  getRevision(
    pathParameters: Readonly<{
      readonly engine_run_id: string
      readonly engine_revision_id: string
    }>,
  ): Promise<EngineRevisionProjectionV1> {
    return this.transport.request<EngineRevisionProjectionV1>({
      method: "GET",
      path: "/api/v1/engine/runs/{engine_run_id}/revisions/{engine_revision_id}",
      pathParameters,
    })
  }

  listEvents(
    pathParameters: Readonly<{ readonly engine_run_id: string }>,
    query: Readonly<{ readonly after_cursor: string; readonly limit?: number }>,
  ): Promise<EventPageV1> {
    return this.transport.request<EventPageV1>({
      method: "GET",
      path: "/api/v1/engine/runs/{engine_run_id}/events",
      pathParameters,
      query,
    })
  }

  listEvidence(
    pathParameters: Readonly<{ readonly engine_run_id: string }>,
    query: Readonly<{ readonly cursor: string; readonly limit?: number }>,
  ): Promise<EvidencePageV1> {
    return this.transport.request<EvidencePageV1>({
      method: "GET",
      path: "/api/v1/engine/runs/{engine_run_id}/evidence",
      pathParameters,
      query,
    })
  }

  getReport(
    pathParameters: Readonly<{ readonly engine_run_id: string }>,
  ): Promise<ReportProjectionV1> {
    return this.transport.request<ReportProjectionV1>({
      method: "GET",
      path: "/api/v1/engine/runs/{engine_run_id}/report",
      pathParameters,
    })
  }

  cancelRun(
    pathParameters: Readonly<{ readonly engine_run_id: string }>,
    body: CancelRunCommandV1,
  ): Promise<EngineRunProjectionV1> {
    return this.transport.request<EngineRunProjectionV1>({
      method: "POST",
      path: "/api/v1/engine/runs/{engine_run_id}/cancel",
      pathParameters,
      body,
    })
  }

  replayRun(
    pathParameters: Readonly<{ readonly engine_run_id: string }>,
    body: ReplayRunCommandV1,
  ): Promise<OpportunityAcceptedV1> {
    return this.transport.request<OpportunityAcceptedV1>({
      method: "POST",
      path: "/api/v1/engine/runs/{engine_run_id}/replay",
      pathParameters,
      body,
    })
  }
}
