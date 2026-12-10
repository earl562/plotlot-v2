import { createHash } from "node:crypto"
import { candidateScreenV1, type CandidateScreenV1 } from "@byright/domain"
import { Pool, type PoolClient } from "pg"
import { z } from "zod"
import { inTransaction } from "./storage-transaction.js"
import { attemptDigest, parcelAttemptSchema, type ParcelAttempt } from "./parcel-attempt.js"

export { migrateCandidateScreenStore } from "./candidate-screen-migration.js"

const opaqueId = z.string().regex(/^[A-Za-z0-9][A-Za-z0-9_-]{0,127}$/)
const revision = z.int().min(1).max(2147483647)
const scopeSchema = z.strictObject({
  tenantId: opaqueId,
  workspaceId: opaqueId,
  analysisId: opaqueId,
  runId: opaqueId,
})
const writeSchema = scopeSchema.extend({
  hostRunId: opaqueId,
  actorId: opaqueId,
  idempotencyKey: opaqueId,
  expectedRevision: z.int().min(0).max(2147483646),
})
export type ScreenScope = Readonly<z.infer<typeof scopeSchema>>
export type ScreenAppend = Readonly<z.infer<typeof writeSchema>>
export {
  scopeSchema as screenScopeSchema,
  writeSchema as screenAppendSchema,
  revision as screenRevisionSchema,
}

// Runtime connection only; migrations and role creation require a separate administrator.
export function openCandidateScreenStore(connectionString: string) {
  const pool = new Pool({
    connectionString,
    max: 1,
    connectionTimeoutMillis: 3000,
    statement_timeout: 8000,
    idleTimeoutMillis: 1000,
  })
  return { store: new CandidateScreenStore(pool), close: () => pool.end() }
}
type Failure =
  | "invalid-input"
  | "stale-revision"
  | "idempotency-conflict"
  | "integrity-failed"
  | "unsafe-role"
  | "run-binding-conflict"
export class CandidateStoreError extends Error {
  constructor(readonly code: Failure) {
    super(code)
  }
}
export function parseScreenAppend(input: ScreenAppend): ScreenAppend {
  const parsed = writeSchema.safeParse(input)
  if (!parsed.success) throw new CandidateStoreError("invalid-input")
  return parsed.data
}
const key = (scope: ScreenScope) => [
  scope.tenantId,
  scope.workspaceId,
  scope.analysisId,
  scope.runId,
]
const digest = (canonical: string) => createHash("sha256").update(canonical).digest("hex")
function snapshot(raw: unknown, failure: Failure) {
  const parsed = candidateScreenV1.safeParse(raw)
  if (!parsed.success) throw new CandidateStoreError(failure)
  // v1 parser reconstructs each strict object in fixed schema-key order, including nested
  // objects. Arrays are ordered observations. PostgreSQL jsonb key ordering is immaterial.
  const canonical = JSON.stringify(parsed.data)
  return { screen: parsed.data, canonical, hash: digest(canonical) }
}
type Stored = {
  readonly run_id: string
  readonly actor_id: string
  readonly revision: number
  readonly payload_sha256: string
  readonly screen: unknown
  readonly parcel_attempt: unknown
  readonly parcel_attempt_required: boolean
  readonly attempt_sha256: string | null
}
function verified(row: Stored, scope: ScreenScope) {
  const { screen, hash } = snapshot(row.screen, "integrity-failed")
  if (row.payload_sha256 !== hash) throw new CandidateStoreError("integrity-failed")
  const attempt = parcelAttemptSchema.nullable().safeParse(row.parcel_attempt)
  if (
    !attempt.success ||
    row.parcel_attempt_required !== (attempt.data !== null) ||
    (attempt.data === null
      ? null
      : attemptDigest([...key(scope), row.revision, hash], attempt.data)) !== row.attempt_sha256
  )
    throw new CandidateStoreError("integrity-failed")
  return { revision: row.revision, payloadSha256: hash, screen, attempt: attempt.data }
}
async function enterScope(client: PoolClient, scope: ScreenScope) {
  // The app login must be a dedicated non-owner, non-bypassing member of the migration's
  // NOLOGIN role. Do not silently run successfully under the administrator's pool.
  const { rows } = await client.query<{ safe: boolean }>(`
    SELECT NOT (rolsuper OR rolbypassrls OR rolcreaterole OR rolcreatedb OR rolreplication)
      AND NOT pg_has_role(session_user, c.relowner, 'MEMBER') AS safe
    FROM pg_catalog.pg_roles, pg_catalog.pg_class c
    WHERE rolname=session_user AND c.oid='byright.engine_revisions'::regclass`)
  if (rows[0]?.safe !== true) throw new CandidateStoreError("unsafe-role")
  await client.query("SET LOCAL ROLE byright_engine")
  await client.query(
    "SELECT set_config('app.tenant_id',$1,true),set_config('app.workspace_id',$2,true)",
    [scope.tenantId, scope.workspaceId],
  )
}

// Trusted internal server port only: scope is supplied by its caller, not authenticated here.
// Stores no command, lead, property, provider response, raw evidence or underwriting decision.
export class CandidateScreenStore {
  constructor(private readonly pool: Pool) {}

  async append(operation: ScreenAppend, result: CandidateScreenV1, parcelAttempt?: ParcelAttempt) {
    const op = parseScreenAppend(operation)
    const item = snapshot(result, "invalid-input")
    const values = key(op)
    const attempt = parcelAttemptSchema.optional().safeParse(parcelAttempt)
    if (
      !attempt.success ||
      (attempt.data &&
        item.screen.stages.identity === "completed" &&
        attempt.data.outcome !== "observed")
    )
      throw new CandidateStoreError("invalid-input")
    const attemptHash = attempt.data
      ? attemptDigest([...values, op.expectedRevision + 1, item.hash], attempt.data)
      : null
    return inTransaction(this.pool, async (client) => {
      await enterScope(client, op)
      // Serialize the complete idempotency namespace, including different run IDs. Independent
      // namespaces need no shared row. Hash collisions can serialize extra work, not mix scopes.
      await client.query("SELECT pg_advisory_xact_lock(hashtextextended($1, 0))", [
        JSON.stringify(values.slice(0, 3)),
      ])
      const existing = await client.query<Stored & { host_run_id: string }>(
        `SELECT run_id,host_run_id,actor_id,revision,screen,payload_sha256,parcel_attempt,attempt_sha256,parcel_attempt_required
        FROM byright.engine_revisions JOIN byright.engine_runs USING(tenant_id,workspace_id,analysis_id,run_id)
        WHERE tenant_id=$1 AND workspace_id=$2 AND analysis_id=$3 AND idempotency_key=$4`,
        [...values.slice(0, 3), op.idempotencyKey],
      )
      const prior = existing.rows[0]
      if (prior) {
        const receipt = verified(prior, { ...op, runId: prior.run_id })
        if (
          prior.run_id !== op.runId ||
          prior.host_run_id !== op.hostRunId ||
          prior.actor_id !== op.actorId ||
          prior.revision !== op.expectedRevision + 1 ||
          receipt.payloadSha256 !== item.hash ||
          prior.attempt_sha256 !== attemptHash
        )
          throw new CandidateStoreError("idempotency-conflict")
        return { revision: receipt.revision, payloadSha256: receipt.payloadSha256 }
      }
      const latest = await client.query<Stored & { host_run_id: string }>(
        `SELECT run_id,host_run_id,actor_id,revision,screen,payload_sha256,parcel_attempt,attempt_sha256,parcel_attempt_required FROM
        byright.engine_revisions JOIN byright.engine_runs USING(tenant_id,workspace_id,analysis_id,run_id)
        WHERE tenant_id=$1 AND workspace_id=$2 AND analysis_id=$3 AND run_id=$4
        ORDER BY revision DESC LIMIT 1`,
        values,
      )
      const head = latest.rows[0] ? verified(latest.rows[0], op).revision : 0
      if (latest.rows[0] && latest.rows[0].host_run_id !== op.hostRunId)
        throw new CandidateStoreError("run-binding-conflict")
      if (head !== op.expectedRevision) throw new CandidateStoreError("stale-revision")
      if (op.expectedRevision === 0) {
        const inserted = await client.query(
          "INSERT INTO byright.engine_runs(tenant_id,workspace_id,analysis_id,run_id,host_run_id) VALUES ($1,$2,$3,$4,$5) ON CONFLICT DO NOTHING",
          [...values, op.hostRunId],
        )
        if (inserted.rowCount !== 1) throw new CandidateStoreError("run-binding-conflict")
      }
      const next = op.expectedRevision + 1
      await client.query(
        `INSERT INTO byright.engine_revisions
        (tenant_id,workspace_id,analysis_id,run_id,revision,actor_id,idempotency_key,screen,payload_sha256,parcel_attempt,attempt_sha256,parcel_attempt_required)
        VALUES ($1,$2,$3,$4,$5,$6,$7,$8::jsonb,$9,$10::jsonb,$11,$12)`,
        [
          ...values,
          next,
          op.actorId,
          op.idempotencyKey,
          item.canonical,
          item.hash,
          attempt.data ? JSON.stringify(attempt.data) : null,
          attemptHash,
          !!attempt.data,
        ],
      )
      return { revision: next, payloadSha256: item.hash }
    })
  }

  async read(scope: ScreenScope, number: number) {
    const row = await this.readVerified(scope, number)
    return row
      ? { revision: row.revision, payloadSha256: row.payloadSha256, screen: row.screen }
      : null
  }

  async readParcelAttempt(scope: ScreenScope, number: number) {
    return (await this.readVerified(scope, number))?.attempt ?? null
  }

  private async readVerified(scope: ScreenScope, number: number) {
    const parsed = scopeSchema.safeParse(scope)
    if (!parsed.success || !revision.safeParse(number).success)
      throw new CandidateStoreError("invalid-input")
    return inTransaction(this.pool, async (client) => {
      await enterScope(client, parsed.data)
      const { rows } = await client.query<Stored>(
        `SELECT run_id,actor_id,revision,payload_sha256,screen,parcel_attempt,attempt_sha256,parcel_attempt_required
        FROM byright.engine_revisions WHERE tenant_id=$1 AND workspace_id=$2 AND analysis_id=$3 AND run_id=$4 AND revision=$5`,
        [...key(parsed.data), number],
      )
      return rows[0] ? verified(rows[0], parsed.data) : null
    })
  }
}
