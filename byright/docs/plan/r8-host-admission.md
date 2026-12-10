# R8 host: initial identity screen

This increment lets a provisioned operator start one identity-only candidate screen for an existing
analysis and retrieve the same stored revision. It is a local, opt-in integration, not a priced
decision, a new frontend, a production deployment, or a five-county accuracy claim.

## Host API

Use `/api/v1/analyses/{analysis_id}/identity-screen?workspace_id={workspace_uuid}` with a verified
Clerk user token. The workspace UUID only selects a persisted grant. The organization, subject,
role, capabilities and a nonsecret reference to the verified token come from the server. A valid
token alone is insufficient; the persisted membership must grant RUN on POST or VIEW on GET.

- POST accepts only `{"idempotency_key":"<UUID>","expected_revision":0}`. Use the same key after
  connection loss. Expected revision zero means *start the initial screen*, not append/replay.
- GET needs no body or client-side run cache. No reservation visible in the current scope: 404.
- A recorded result (200) includes `analysis_id`, stable `run_id`, `revision`, `payload_sha256`,
  the finite engine `code`, `pricing_status` and `release_status`. The initial revision is 1.
- If dispatch may have occurred but no verified result is available, return 202 with
  `state:"dispatch-uncertain"`, the stable run ID and a finite code. Revision, hash, pricing and
  release remain null. Retry GET; never presume a missing engine row permits a second execution.
- Changed intent, reuse of an initial key for another analysis, a different key after reservation,
  or nonzero expected revision conflicts (409). Unconfigured or saturated engine before a new
  reservation: 503, no reservation. Saturation on an existing receipt: 202 `runner-busy`,
  `Retry-After: 1`. No automatic provisioning or fixture fallback.

The user cannot send the private invocation. The server joins Analysis, its Project and its Site
inside the admitted workspace. Site address, optional parcel ID, `facts_json.county`, and
`facts_json.municipality` (or consistent `city`) are the subject inputs. The saved analysis must
have `metadata_json.development_program_id` and a valid `metadata_json.acquisition_profile`
under the existing generated protocol. An incomplete/unsupported county input or missing required
profile/configuration returns 422 before initial dispatch. Existing metadata is subject input, not
verified evidence. All five supported contract counties remain representable; engine support is a
separate gate. No synthetic profile, municipal assignment or parcel ID is supplied.

## Storage, runtime and rollback

Alembic `017_identity_screen_starts` after `016_member_clerk_org` creates the insert-only host
reservation under forced workspace RLS. It stores IDs, original project/site bindings, actor and
token references, time and hashes, not the bearer, address, profile, external observation, or
engine screen. Separate uniqueness constraints cover workspace + operation-specific idempotency
key and workspace + initial analysis. The semantic intent hash binds the subject/profile, actor
and host relationships; token rotation and submission time do not change intent. Initial command
IDs are random and namespaced; only the winner commits the IDs and may execute.

Admission and reservation commit before subprocess I/O. A retry or GET can only read an existing
engine run. Before handing out any successful or uncertain receipt, the host verifies the same
token again and checks the current membership, capability, organization, workspace, analysis and
original project/site relationships in a short new transaction. A mid-flight revocation or
reassignment can therefore deny disclosure even though a result or reservation now exists.

See the [private wire](r8-host-engine-contract.md) and [engine receipt](r8-engine-runner.md).
`PLOTLOT_BYRIGHT_LOCAL_RUNNER=1` enables the host transport only when the built fixed Node module
and a distinct restricted R6 PostgreSQL database/role are configured. Use a plain
`BYRIGHT_ENGINE_DATABASE_URL` (no query/fragment); do not put credentials into request bodies,
argv, logs or source control. Node receives only the engine DSN and the server-owned
`BYRIGHT_PBC_PARCEL_LIVE` setting. No live observation is made unless its value is exactly `1`.
Do not run the R6 and host migration programs against the same cluster: their role namespaces
overlap. The existing Python-only Docker image does **not** package the engine.

The host admits up to four child invocations per application worker with no waiting queue. New
starts claim capacity before committing a reserve. Each child is limited to 35 seconds and 64 KiB
in each direction; stderr is discarded, and malformed/oversized output never crosses into the
browser. These are per-worker bounds, not a fleet-wide operating budget. Disable either runtime
flag to stop that capability. Retain historical reservations when disabling the feature. The
017→016 downgrade removes the reservation table; its empty-table rollback and re-upgrade test
uses an invocation-owned disposable cluster only, not a populated operational database.

## Local verification

Source baseline `abfb8354899deb595d478a2ebdedb8b44ec79983`; Python 3.12.13;
`plotlot/uv.lock` SHA-256 `8f7f05b58dc78dfb5c271726d71b4b77242215f2f05dabd2fed3cddbf0a47bd2`.
Final 18-file Python source/test manifest SHA-256:
`6a9008e6def4a677263cf2e0c77bae43dfbcec756d06c33e326333ac1a65690d`.
These identify the precommit worktree; the publishing owner records the exact release-candidate
commit separately. Invocations and evidence are under `.omo/evidence/r8-host/` in the delivery
worktree.

The two-cluster test is intentionally explicit: from `byright/`, run
`npx --yes --package=node@24.23.0 --package=pnpm@10.23.0 --call 'pnpm build && pnpm verify:host-engine'`
with the two pinned test images already cached. It creates invocation-owned R6 and host databases
on dynamic loopback ports; it does not accept an external DSN. A signed synthetic analyst starts
the actual FastAPI → Node → R6 path. A new Python interpreter with new database pools runs GET and
exact POST retry; the restricted R6 audit confirms one matching revision/hash and a disabled,
not-attempted observation. No customer data, actual production keys or live provider features are
used. On the final host freeze, the joint case passed, 118 targeted host/security/contract checks
passed, and 1,894 host unit tests passed. Other tests cover concurrent starts, uncertain dispatch,
changed subject, token rotation, revocation, limits, scope denials and rollback. The authenticated
frontend flow, verified comparable sales, acquisition ranges, live rights and production readiness
are not proved here.
