export type AcquisitionProfileV1 = {
  readonly asking_price_cents?: number | null
  readonly buyer_kind: "general-contractor-developer" | "private-investor" | "land-developer"
  readonly strategy:
    | "build-to-sell"
    | "build-to-rent"
    | "renovate"
    | "teardown"
    | "subdivision"
    | "hold"
  readonly target_margin_basis_points: number
}

export type ActorContextV1 = {
  readonly actor_id: string
  readonly actor_type: "user" | "service"
  readonly capabilities: readonly string[]
  readonly role: "owner" | "admin" | "analyst" | "reviewer" | "viewer" | "service"
  readonly tenant_id: string
  readonly token_id: string
  readonly verified_at: string
}

export type CancelRunCommandV1 = {
  readonly actor: ActorContextV1
  readonly deadline_at: string
  readonly engine_run_id: string
  readonly expected_revision_number: number
  readonly host: PlotLotHostContextV1
  readonly reason_code: "user-requested" | "deadline-exceeded" | "superseded"
  readonly schema_version: "CancelRunCommandV1"
}

export type EngineEventProjectionV1 = {
  readonly causation_event_id?: string | null
  readonly cursor: string
  readonly engine_revision_id: string
  readonly engine_run_id: string
  readonly event_id: string
  readonly event_type:
    | "run-accepted"
    | "stage-started"
    | "evidence-recorded"
    | "revision-completed"
    | "run-blocked"
    | "run-cancelled"
    | "run-failed"
    | "run-replayed"
  readonly occurred_at: string
  readonly payload_sha256: string
  readonly schema_version: "EngineEventProjectionV1"
  readonly sequence: number
}

export type EngineRevisionProjectionV1 = {
  readonly blocker_codes: readonly string[]
  readonly created_at: string
  readonly engine_revision_id: string
  readonly engine_run_id: string
  readonly evidence_ids: readonly string[]
  readonly parent_engine_revision_id?: string | null
  readonly pricing_status: "unpriced" | "provisional" | "evidence-supported"
  readonly processing_status: "queued" | "running" | "complete" | "blocked" | "cancelled" | "failed"
  readonly projection_sha256: string
  readonly readiness_status: "blocked" | "provisional" | "ready"
  readonly release_status: "blocked" | "eligible" | "released" | "revoked"
  readonly review_status: "unreviewed" | "review-required" | "approved" | "changes-requested"
  readonly revision_number: number
  readonly schema_version: "EngineRevisionProjectionV1"
}

export type EngineRunProjectionV1 = {
  readonly created_at: string
  readonly current_engine_revision_id: string
  readonly current_revision_number: number
  readonly deadline_at: string
  readonly engine_run_id: string
  readonly host_analysis_id: string
  readonly host_run_id: string
  readonly processing_status: "queued" | "running" | "complete" | "blocked" | "cancelled" | "failed"
  readonly schema_version: "EngineRunProjectionV1"
  readonly tenant_id: string
  readonly terminal: boolean
  readonly updated_at: string
}

export type EventPageV1 = {
  readonly items: readonly EngineEventProjectionV1[]
  readonly next_cursor?: string | null
  readonly schema_version: "EventPageV1"
}

export type EvidencePageV1 = {
  readonly items: readonly EvidenceProjectionV1[]
  readonly next_cursor?: string | null
  readonly schema_version: "EvidencePageV1"
}

export type EvidenceProjectionV1 = {
  readonly claim_key: string
  readonly effective_at?: string | null
  readonly engine_revision_id: string
  readonly engine_run_id: string
  readonly evidence_id: string
  readonly replay_uri: string
  readonly retrieved_at: string
  readonly schema_version: "EvidenceProjectionV1"
  readonly source_name: string
  readonly source_sha256: string
  readonly source_url: string
  readonly support_status: "accepted" | "ambiguous" | "stale" | "conflict" | "unsupported"
}

export type OpportunityAcceptedV1 = {
  readonly engine_revision_id: string
  readonly engine_run_id: string
  readonly event_cursor: string
  readonly host_analysis_id: string
  readonly host_run_id: string
  readonly processing_status: "queued" | "running" | "complete" | "blocked" | "cancelled" | "failed"
  readonly retry_after_seconds?: number | null
  readonly reused: boolean
  readonly revision_number: number
  readonly schema_version: "OpportunityAcceptedV1"
}

export type OpportunityCommandV1 = {
  readonly acquisition_profile: AcquisitionProfileV1
  readonly actor: ActorContextV1
  readonly host: PlotLotHostContextV1
  readonly opportunity: OpportunitySubjectV1
  readonly requested_fact_families: readonly (
    | "property-identity"
    | "local-truth"
    | "constraints-capacity"
    | "market-evidence"
    | "underwriting"
    | "opportunity-analysis"
  )[]
  readonly schema_version: "OpportunityCommandV1"
}

export type OpportunitySubjectV1 = {
  readonly address: string
  readonly county: "miami-dade" | "broward" | "palm-beach" | "mecklenburg" | "gaston"
  readonly development_program_id: string
  readonly external_id: string
  readonly municipality: string
  readonly parcel_id?: string | null
}

export type PlotLotHostContextV1 = {
  readonly deadline_at: string
  readonly host_analysis_id: string
  readonly host_run_id: string
  readonly idempotency_key: string
  readonly protocol_version: "plotlot-byright.v1"
  readonly request_id: string
  readonly request_sha256: string
  readonly submitted_at: string
  readonly tenant_id: string
  readonly workspace_id: string
}

export type ProtocolErrorV1 = {
  readonly category:
    | "validation"
    | "authentication"
    | "conflict"
    | "not-found"
    | "transient"
    | "internal"
  readonly code:
    | "REQUEST_INVALID"
    | "UNKNOWN_PROTOCOL_VERSION"
    | "AUTH_CONTEXT_INVALID"
    | "DEADLINE_EXCEEDED"
    | "IDEMPOTENCY_BODY_CONFLICT"
    | "STALE_REVISION"
    | "RUN_NOT_FOUND"
    | "REVISION_NOT_FOUND"
    | "CURSOR_INVALID"
    | "CANCELLATION_CONFLICT"
    | "REPLAY_CONFLICT"
    | "ENGINE_UNAVAILABLE"
    | "INTERNAL_ERROR"
  readonly engine_revision_id?: string | null
  readonly engine_run_id?: string | null
  readonly http_status: 400 | 401 | 404 | 409 | 422 | 429 | 500 | 503 | 504
  readonly message: string
  readonly request_id: string
  readonly retryable: boolean
  readonly schema_version: "ProtocolErrorV1"
}

export type ReplayRunCommandV1 = {
  readonly actor: ActorContextV1
  readonly deadline_at: string
  readonly engine_run_id: string
  readonly from_revision_number: number
  readonly host: PlotLotHostContextV1
  readonly replay_mode: "full" | "from-failed-stage"
  readonly schema_version: "ReplayRunCommandV1"
}

export type ReportProjectionV1 = {
  readonly created_at: string
  readonly engine_revision_id: string
  readonly engine_run_id: string
  readonly evidence_ids: readonly string[]
  readonly host_run_id: string
  readonly pricing_status: "unpriced" | "provisional" | "evidence-supported"
  readonly processing_status: "queued" | "running" | "complete" | "blocked" | "cancelled" | "failed"
  readonly readiness_status: "blocked" | "provisional" | "ready"
  readonly release_status: "blocked" | "eligible" | "released" | "revoked"
  readonly report_id: string
  readonly report_sha256: string
  readonly review_status: "unreviewed" | "review-required" | "approved" | "changes-requested"
  readonly schema_version: "ReportProjectionV1"
}
