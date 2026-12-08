# R8: authenticated host-to-engine execution

Engineering increment under the approved five-county goal; not a replacement completion contract.
Baseline: `abfb8354899deb595d478a2ebdedb8b44ec79983`. Preserve PlotLot's existing frontend.
Core release still requires independently verified comps and defensible acquisition ranges.

## Outcome and implementation choice

An authorized operator starts a parcel-identity screen from an existing host analysis and reads
the same persisted result after refresh/restart. Host authentication and a committed execution
reservation precede engine/provider access. Missing evidence yields a durable explicit blocker.
This does not activate sale discovery, qualified comps, prices, or release.

Use a fixed, server-launched Node entry point over bounded stdin/stdout rather than adding a new
public service or letting the browser submit raw engine commands. This is the coordinator's
implementation choice, not a newly requested product. It is opt-in; the existing Python-only
deployment does not contain Node or the engine. Production compatibility requires a tested composed
artifact; no deployment or platform setting changes are authorized. Do not claim a local runner
works in the existing image. Keep host and R6 storage in separate database/role namespaces.

## Shared boundary (freeze with both implementers before integration)

The private envelope is `ByRightLocalInvocationV1`, with a discriminated operation:

- `execute`: the existing generated `OpportunityCommandV1` plus R6 `ScreenAppend`.
- `read`: R6 `ScreenScope` plus positive revision number.

One invocation consumes exactly one bounded JSON value and emits exactly one bounded JSON result;
no shell, stdout logs, arbitrary executable/module path, provider URL or caller-provided credentials.
The engine owner specifies the exact strict field names and finite error/result variants in this
document before the host owner binds them. Existing generated engine protocol schemas remain
authoritative for the embedded command. The runner calls the actual workflow and R6 store, then
returns its validated, hash-checked stored revision, not a synthetic projection or fixture shortcut.
Do not duplicate domain calculations in Python. No public raw-envelope endpoint is introduced.

### Frozen local wire v1

Fixed executable: Node with the fixed module `byright/packages/workflows/dist/local-runner.js`.
No arguments after the module. UTF-8 JSON on stdin to EOF, at most 65,536 bytes; stdout is one
UTF-8 JSON value plus LF (at most 65,536 bytes total). Protocol responses including finite errors
exit 0; nonzero exit, timeout, or malformed output is subprocess failure/uncertain dispatch.
Only the following exact object keys are allowed:

- Execute: `{"version":"ByRightLocalInvocationV1","op":"execute","command":OpportunityCommandV1,"append":ScreenAppend}`.
  This entry accepts only `requested_fact_families:["property-identity"]`.
- Read: `{"version":"ByRightLocalInvocationV1","op":"read","scope":ScreenScope,"revision":1}`.
  Revision is an integer in [1,2147483647]. R6 scope keys: tenantId, workspaceId, analysisId, runId.
  Append additionally requires hostRunId, actorId, idempotencyKey, expectedRevision (0..2147483646).
- Success (both operations): `{"ok":true,"revision":1,"payloadSha256":"<64 lowercase hex>","screen":CandidateScreenV1}`
  from the hash-checked stored revision. A missing read is an error, not a new run.
- Error: `{"ok":false,"code":"..."}`. Codes: invalid-input, not-found, stale-revision,
  idempotency-conflict, run-binding-conflict, integrity-failed, unsafe-role, engine-unavailable.
  No raw diagnostics or provenance payload crosses stdout. Server-only env: BYRIGHT_ENGINE_DATABASE_URL
  (restricted R6 PostgreSQL login), BYRIGHT_PBC_PARCEL_LIVE (only exact `1` enables a single
  fixed public parcel query; unset/other means no query). Do not forward the host database DSN.

## Host ownership

The host owner owns Python API/admission, reservation migration and repository, subprocess adapter,
host tests, and its receipt. The engine owner owns TypeScript entry point/codec, observation adapter,
engine tests and its receipt. Primary owns coordination, shared contract decisions, CI and goal ledger.
No simultaneous changes to shared manifests; coordinate first. Independent review follows a freeze.

Reuse R7 verified membership admission and preserve the provider organization separately from the
host workspace UUID. Derive a nonsecret token/session reference only after verification; never save
the bearer token. Scope lookup of Analysis, Project and Site to the authorized workspace and verify
their relationships. Browser input may select an analysis and request identity screening, but cannot
override actor, tenant, address, evidence, role, provider permissions or readiness.

Construct the existing typed command server-side, using stable distinct namespaced IDs, real time,
bounded deadline and deterministic semantic request hash. Do not invent missing site county/city/
parcel metadata. Reject malformed inputs before dispatch. Preserve the five-county enumeration;
an unsupported engine county remains explicitly unsupported, not promoted.

Reserve workspace/operation/idempotency intent durably and commit before dispatch. Concurrent exact
retries must return the existing execution; changed intent conflicts. Expected revisions must reject
stale writes. R6 append idempotency is not pre-provider admission. Do not hold the R7 membership/read
transaction while performing provider I/O. Every retry/read rechecks current access. A crash after
uncertain dispatch may reconcile a stored revision, but cannot blindly repeat provider access.
Use bounded execution/time/output limits and redacted finite errors; do not put commands or secrets
into process arguments or logs. Keep raw engine endpoints unavailable until their own composition.

## Observation and frontend gates

Supply real observation capabilities, not a permanently hardcoded missing-observation stub. Begin
with an identity-safe Palm Beach public parcel reader: exact PCN, unique complete response, minimum
fields, current capture time and explicit source/attempt provenance. Do not copy the old first-feature
or arbitrary-digit-stripping adapter. Live access requires server-owned explicit configuration and a
reviewed official endpoint; recorded synthetic transports prove mechanics only, not factual accuracy.
Other counties remain unsupported until their adapters and independent evidence exist.

After backend/engine integration is proven, extend the existing analysis page with submit, durable
status/blocker, revision and unpriced state. A provisioned workspace deep link is only a selector;
the server decides access. No browser localStorage identity, automatic membership provisioning,
parallel frontend, demo success fallback, frontend pricing, or provider calls.

## Required evidence

Characterize absent engine composition, then prove actual FastAPI -> built Node -> restricted R6
PostgreSQL execution plus read after restart. Authorized user succeeds; viewer create, revoked read,
cross-workspace access and forged actor fail before engine access. Concurrent retries launch at most
one observation; conflicting intent fails; interrupted dispatch reconciles or remains explicit.
Wrong/duplicate parcel never advances. Missing allowed evidence persists a blocker, not a price.
Validate the composed runtime artifact and existing-page submit/refresh/deny behavior; disclose any
unavailable live identity/data prerequisites separately. Preserve current host/engine regression gates,
use invocation-owned databases with exact cleanup, and independently review before publication.
