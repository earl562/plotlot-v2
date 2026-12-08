# R6 — durable, redacted candidate-screen revisions

**Status: internal result storage only.** The existing R5 executor can now write its actual
result to PostgreSQL and read a numbered revision back after restart. A successful screen still
means candidates for review, zero verified comps, unpriced, release blocked. No host route, UI,
customer system, credential or provider configuration changed.

## Migration and ownership

Starting target: `03f6b6fb7bdab3cf0f5dfffe32a562688b8dbfdf`. Protected source:
`0b07921cf0d37df9ca1be9743e29a1af387cd795`, specifically
`packages/data/migrations/001_durable_tenant_storage.sql` and `packages/data/src/persistence.ts`.
The source's composite tenant foreign keys, forced row security, immutable-row triggers,
transaction-local scope and atomic run/revision write are the basis for this adaptation.

The destination [migration](../../packages/data/migrations/001_candidate_screen.sql) starts a
**new lineage for an empty, dedicated database and role namespace**, not an upgrade to a
populated source schema. It keeps only engine runs and revisions, now scoped by tenant and
workspace. Analysis ID, host execution ID and engine run ID are distinct. One host execution
binds to one engine run within a tenant/workspace. The installer locks the migration transaction,
records the SQL bytes' SHA-256 and refuses unknown versions or nonmatching checksums. This is
migration-history validation, not a live schema drift auditor.

The original serializer couples the full workflow to private intake, 23 record families,
evidence and decisions; it marks plaintext JSON as AES-encrypted. None of that crosses this
boundary. The [domain format](../../packages/domain/src/candidate-screen.ts) accepts only the
ordered R5 stage trace/statuses, finite codes, bounded counts and redacted attempt labels.
Unexpected fields, contradictory traces and promoted outcomes fail. The [repository](../../packages/data/src/candidate-screen-store.ts)
stores that format as **plaintext JSONB**. Opaque server-supplied routing/audit IDs are separate
plaintext columns, not a place to put personal information or addresses.

The internal [workflow operation](../../packages/workflows/src/record-candidate-screen.ts)
compares the command's tenant, workspace, actor, host run, analysis and operation key to
separately supplied context **before** reading observations. It calls R5 and passes its result
to the store. Equality is **not authentication**; do not expose this port to untrusted clients.
The restricted login has SELECT/INSERT only on the two tables. Pool checkouts are scoped to
one transaction; tenant/workspace settings are transaction-local. RLS assumes credentials and
scope selection are held by a trusted server, not an arbitrary SQL client.

## Write and read semantics

- The caller supplies the expected revision (zero to create). A transaction persists the binding
  and exactly one result revision, or neither. Concurrent writers in an analysis serialize.
- The append key is scoped to tenant, workspace, analysis and the single append operation.
  A retry must also match the engine/host run, actor, expected revision and canonical result
  digest. An exact retry returns its original receipt even after later revisions. A different
  intent using the same key, or a new key using a stale revision, fails.
- The parser detaches inputs before database I/O. On read, replay and append-to-head it parses
  and rehashes the stored payload. The digest detects changes to the payload alone; it is not a
  signature, a hash chain, proof against a database administrator, or evidence that a provider
  actually observed a property. No host command, property identifier/address, provider response,
  individual comparable, price, document or raw evidence is persisted.
- These guarantees cover **result append**. The workflow wrapper may execute the supplied reads
  again on retry. It is not command deduplication before provider access, full event sourcing,
  interrupted-stage replay, a latest-projection service or a release workflow.

## Reproduction and observed proof

Use the [README commands](../../README.md) with Node 24.23.0, pnpm 10.23.0 and a local Docker
daemon. After the explicit image pull, `pnpm verify:storage` takes **no arguments or external
database URL**. The test creates a Docker-generated labeled volume and unique labeled container,
checks the volume mount before starting, discovers a dynamic loopback port, then compares the
cluster identifier over the published port with the identifier queried inside its exact
container. It uses generated disposable passwords. After restart it checks identity again.
Cleanup checks the invocation label and resource identities; no prune, shared name, external
database or Compose teardown is involved. The historical shared-port/tmpfs launcher was not
copied. Provider/customer environment is not forwarded.

Local proof on the frozen 19-file non-document change set (SHA-256
`6d93a8d0fc06f82e3eef19c7c71430d778024b427f6279dc90bf1fe1902b98a1`):

- `pnpm verify`: current generated contract, package builds, 128 workspace tests, and inventory
  verification passed. Zero scope coordinates were promoted.
- `pnpm verify:storage`: eight real PostgreSQL subtests passed (nine reported including the
  enclosing test), no skips. One synthetic R5 screen had one land and one finished-sale candidate;
  a separate blocked screen had no identity observation. Concurrent scopes, immutable checked
  inputs, same-key retry, stale/conflicting keys, one-to-one host/engine binding, forced revision
  insertion failure with no orphan run, non-owner isolation on both tables, and restart were tested.
  Missing context, cross-tenant and same-tenant cross-workspace inserts were denied. A privileged
  login could not be used as the repository login. Role grants and owner-level immutable triggers
  were exercised separately.
- A deliberate change to the **stored payload** after restart made read and replay fail. A new
  append initially succeeded after head corruption (red); checking the head payload fixed that.
  Two concurrent engine IDs initially bound to one host run (red); the scoped database unique
  constraint and typed conflict fixed it. The final runs left no labeled container or volume.
- Workflow syntax and whitespace checks passed. See the [execution checkpoint](execution-progress.md)
  for independent review, publication and exact-head remote verification; local proof does not
  substitute for those steps.

## Explicit gates still closed

No authenticated PlotLot composition or end-to-end lifecycle, encryption/key management, retention
or deletion implementation, restore-to-new-cluster proof, customer data, qualified comps, acquisition
range, approvals or release. A restart on the same volume is not backup recovery. Public creation
remains `503 ENGINE_UNAVAILABLE`; the existing frontend is unchanged.
