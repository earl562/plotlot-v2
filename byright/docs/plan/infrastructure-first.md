# Build order: infrastructure before county features

This orders work under the [active goal](../goals/plotlot-land-deal-evaluation.goal.md); it does not replace its product acceptance criteria. Use the existing PlotLot UI as a client of the harness. Defer new county adapters, comp research, pricing features and UI expansion until the following minimum foundation is demonstrated. Do not require a new vendor, model or service to demonstrate a boundary.

| Order | Reuse | What unlocks the next step |
| --- | --- | --- |
| 1. Recover one isolated run | Existing authenticated host, ByRight runner, two disposable stores and signed browser journey | One initiation; same run ID, revision and fingerprint after restart; a fresh viewer makes no write and sees no unreleased price; verified cleanup. Require the same outcome in the PR check, not just locally. |
| 2. Trace and replay failures | Existing run events, structured runner observations and immutable evidence references | A redacted trace links the failing stage, policy decision and revision; replay the same recorded inputs without a live lookup or a duplicate write. Demonstrate what changes on refresh. Record measured latency and actual usage; mark unknown costs unknown. |
| 3. Govern tools and models | Existing tool registry, policy check and signed user/workspace admission | Prove one allowed read, denied scope, revoked/expired access and unavailable connector at the actual adapter. No provider secret or unrestricted command access for the model. Use code for permissions and math; version and trace model routes. |
| 4. Close the repair loop | Existing feature worktree, draft PR, hosted evaluation and read-only PR gate | Link one reviewed failure to an independent expected result, reproduce it, verify a scoped repair on the exact PR head and leave promotion to a human. Branch changes, retries and unresolved failures never silently count as a pass. |

Start with one synthetic run, not five versions of the infrastructure. [Existing restart evidence](viewer-recovery-evidence.md), [hosted missing-metric rejection](hosted-evaluation-transport.md) and [hosted omitted-case rejection](hosted-decision-case-proof.md) are distinct proofs. None demonstrates real-market accuracy. Resume product qualification afterward: the first release still needs independently verified comps and a defensible acquisition range, through the same PlotLot frontend.

The first real evidence integration uses [official public GIS](public-gis-sources.md). Prefer permitted downloads with versioned local copies; do not interpret a public viewer as permission for a commercial live connection. Verify the parcel identifier, geometry and governing jurisdiction before applying municipality-specific standards.
