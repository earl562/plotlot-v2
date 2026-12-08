# R8 engine: local identity screen and redacted observation audit

The host launches the [fixed private runner](../../packages/workflows/src/local-runner.ts).
It accepts one bounded identity-only command or scoped revision read, not HTTP or a provider
configuration from the caller. The engine checks the generated command, host binding, restricted
R6 database role and expected revision before observation. Execution calls the existing
`recordCandidateScreen`, commits the screen and its attempt together, then reads/revalidates
that revision. This is an internal candidate screen, **not** legal authority, a verified comp,
a price or a release. The host owns authorization, process deadlines and pre-dispatch reservations.
See the [frozen wire](r8-host-engine-contract.md) for byte limits, responses and opt-in settings.

## Parcel source, rights and limits

The [County Property Appraiser GIS page](https://pbcpao.gov/departments/gis.htm) directs users to
the [county open data catalog](https://opendata2-pbcgov.opendata.arcgis.com/). On 2026-12-08, a
metadata-only check of the [county GIS layer](https://services1.arcgis.com/ZWOoUZbtaYePLlPw/arcgis/rest/services/Parcels_and_Property_Details_WebMercator/FeatureServer/0)
and [public item at review time](https://www.arcgis.com/home/item.html?id=2a7d320a1a594e7aa7edd347c3319db3)
confirmed publisher PBCGOV_GIS, public access and an as-is disclaimer. The item ID is not a
runtime dataset-version pin. Open access is not customer rights activation or an accuracy
certification. No live parcel features or private leads were used in this verification.

Explicit server permission permits one fixed-endpoint query for a validated 17-digit PCN. The
reader requests PARID, PARCEL_NUMBER, SITE_ADDR_STR, MUNICIPALITY and ACRES, no geometry, mailing
fields, owner information, prices or sales. It bounds the response to 32 KiB, with no redirects
or retries, and the lesser of four seconds and the remaining command window for the request.
Duplicate JSON members, provider errors, truncation, ambiguous rows, malformed attributes and
PCN/city conflicts cannot become accepted observations. The workflow compares the observed
address with host input; uncorroborated address formats abstain. A single point-in-time assessor
observation is not municipal jurisdiction adjudication. Four other counties remain unsupported.

## Migration, rollback and provenance

Apply the existing administrative `migrateCandidateScreenStore` to the dedicated R6 database.
It reconciles checksummed migration 001 (unchanged) and
[002](../../packages/data/migrations/002_parcel_observation_attempt.sql) in one transaction.
The added audit uses the same immutable revision, forced row security, permissions and scope.
Historical v1 rows stay readable without a fabricated attempt. An R8 identity-stage revision
has a required-attempt discriminator, strict source/parser label, mode, current UTC capture
time, finite outcome and optional SHA-256 of the normalized selected source attributes.
The audit digest binds these fields to tenant, workspace, analysis, run, revision and the
existing screen digest. The store rechecks them on read and compares them on an append retry.
An unsupported county does not emit a Palm Beach attempt. The private wire remains unchanged;
`readParcelAttempt(scope, revision)` is a restricted internal audit operation.

This is not a signed evidence chain, privileged-administrator tamper protection, raw document
retention or full source replay. To stop runtime use, disable the host runner and source flag.
Do not drop immutable attempt columns to roll back the app: retain receipts and forward-fix.
An injected version-registration failure proved transactional rollback of migration 002 before
retrying against a populated v1 database.

## Verification receipt (precommit worktree)

Baseline `abfb8354899deb595d478a2ebdedb8b44ec79983`; Node 24.23.0, pnpm 10.23.0. Lock SHA-256:
`3ba303e0d1c01849f797f8e56c3d79ab7e55bd07bc03b77d844ca5b864c82853`. Wire document SHA-256:
`8f7be1b86667559cd434e3196f000cc10cc8f6f0f833c71e3849f467f85461f1`. R6 migration 002 SHA-256:
`104dc23dbfc21bded4040e1087404c197fc0cd47b405bee5866d16cb92bba3e3`.
Frozen engine source-manifest SHA-256:
`d441ae361679eb95b43e5a8e7e6a47c5d12e1f59be3d2db962ba15b9cd6de201`.
All commands below run from `byright/`. Local artifacts are under `.omo/evidence/r8-engine/`
at the delivery repository root; the tests are committed-source reproducible, not dependent on
the ignored local evidence directory.

| Invocation / scenario | Binary observable | Captured artifact |
|---|---|---|
| Focused Vitest on the absent built runner; later raw county duplicate-key regression | Missing process failed the protocol assertion; duplicate conflicting members read as observed **before** the fix | `absent-runner-red.txt`, `duplicate-key-observation-red.txt` |
| `pnpm verify`: schema generation, TS build, codec, adapter, workflows and historical ledger | Malformed/oversize, duplicate-key and alien-field requests fail; 132 tests pass, 0 promoted coordinates | `verified-engine.txt` |
| Metadata GETs to the above layer/item JSON, **not** /query | Publisher, access, as-is terms and exact five field names/types recorded; 0 parcel requests | `county-metadata.json` |
| `pnpm verify:storage`: existing R6 restricted role, append, scope, rollback, restart | 9 passed, no skip | `verified-engine.txt` |
| `pnpm verify:runner`: actual built child with synthetic command; separate synthetic HTTP responses for matching/wrong/duplicate rows through the actual workflow/store | Restart preserves revision 1, identical hash and disabled/not-attempted audit. Synthetic matching record retains observed digest; wrong/duplicate block, all four unsupported counties make 0 reads. No prices, no release. Privileged runtime denied, cross-scope read absent, altered-attempt retry conflicts, paired deletion refused, revision-hash swap detected, populated v1 row preserved after failed/then successful upgrade. | `verified-engine.txt` |
| `pnpm verify:host-engine`: separately owned PostgreSQL clusters, FastAPI → built Node → R6; fresh interpreter/app/Node read and retry | One actual pytest passes, persisted hash and blocker match, source disabled | `verified-engine.txt` |

The launchers create exact-labeled temporary resources and verify ownership and cleanup. They
never select an ambient database. No existing deployment compatibility, live-property accuracy,
county-wide legal coverage, comp approval, acquisition range or customer release is established.
