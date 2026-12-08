# R3 — five-county command boundary and generated consumer

This is a transport migration, not a new execution path. The user-visible change is that a new
Charlotte or Gastonia request can cross the host's input boundary. The engine is not composed.
None of these requests returns a run, price, readiness promotion or decision.

| Public synthetic request to `POST /api/v1/engine/opportunities` | Before | After |
| --- | --- | --- |
| Mecklenburg / Charlotte; Gaston / Gastonia | 422 invalid | 503 `ENGINE_UNAVAILABLE`, retryable |
| Miami-Dade, Broward, Palm Beach | 503 unavailable | Same |
| San Diego | 503 unavailable | 422 `REQUEST_INVALID`, not retryable |
| Wake (out-of-scope control) | 422 invalid | Same |

## Provenance and scope

Imported the generator, protocol guard, component validator and public redacted consumer suite
from the engine at `0b07921cf0d37df9ca1be9743e29a1af387cd795`. The host at pre-slice
`8c33ae0fc951f85d990a977888d8b72dabb642d1` already owned the Python schema, exporter,
router and typed HTTP errors. Only the create subject uses a county field; the historical
read models, stored records and domain fixtures are unchanged.

Regenerated all four bindings from the dedicated host export, not from the prior generated copy.
The host snapshot SHA-256 is `7c2cbd64f481ce0e8a78f247c58a389c6de45af209f651964183618447d96be0`.
The engine's differently formatted JSON represents the same document. Generation is confined to
this checkout, rejects unexpected routes/methods, unreachable types, external references,
example fields, handwritten mirrors of generated components and linked destination files. Check
mode compares bytes without writing. The validation helper checks the published transport shape;
host-only rules such as tenant equality and deadline duration remain the host's responsibility.

No fixture collection, real address/APN, lead, protected checkout path or raw historical evidence
was imported. The source's `packages/protocol-client` identity-only placeholder and API provider suite
were not imported. The latter includes a raw-address example of uncertain provenance; the same
generator rejection is exercised with a deliberately redacted value. No API app, database, migration,
HTTP transport implementation, frontend, credential or RentCast integration came with this slice.

## Behavioral evidence

- The production router test first failed exactly for the two NC counties and San Diego; after
  changing the host model, the seven-row matrix and existing runtime-error tests passed.
- Two independently materialized host exports match the committed artifact byte for byte. A
  disposable generation run detects a changed client file without repairing it. Other failing
  cases exposed an unwanted HTTP method, a missed sibling mirror and a linked output path before
  those guards were tightened.
- Source generation previously erased the revision type to `unknown`. It now preserves revision
  fields even with conditional release refinements. The consumer rejects release with no evidence
  or an unresolved blocker, zero asking price, oversized fields, invalid/unzoned timestamps
  and invalid error retryability. These are structural checks, not evidence adjudication.
- A local probe imported the **built** `@byright/contracts` package, invoked
  `createOpportunity`, sent its emitted method/path/body through PlotLot's actual FastAPI app
  in-process, and validated the returned `ProtocolErrorV1` with the same exported schema.
  Both NC requests returned correlated 503s with no engine ID; San Diego returned a correlated
  422 with no engine ID. No live providers or customer records were involved. Pricing, comp
  precision, provider cost and runtime stages were not evaluated.
- The domain fixture's historical projection hash remains
  `ab82ad9aaebc10b32535ae89556f772827b00b72ef90a55cec2553b0ddab033f`. The existing
  receipt continues to report 90 historical rows, 110 five-county inventory rows and zero promotions.

Reproduce the offline gates with the [workspace instructions](../../README.md#run-the-offline-checks).
Final commit and CI identities belong to the PR receipt, not to this pre-commit local observation.
