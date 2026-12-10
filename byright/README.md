# ByRight foundation inside PlotLot

This is a **runnable public subset**, not the full engine, a second web app, or an operating investment service.
PlotLot retains its existing frontend, authentication and lifecycle. No providers or customer systems are contacted by this suite.

## Run the offline checks

From `byright/`, with Node 24.23.0, pnpm 10.23.0, and Python 3.8+ available as `python3` for the standard-library pricing cross-check:

```sh
pnpm install --frozen-lockfile --ignore-scripts
pnpm verify
```

This checks generated-client freshness, compiles the domain, contracts, Palm Beach adapter and candidate-screen workflow,
runs their public-fixture suites, and checks the existing
host's accepted and absent-persona fixtures against the historical decision contract. The JSON receipt
reports the Git revision, lockfile hash, default 90 and opt-in 110 inventory coordinates and zero
promotions. An old synthetic Miami ceiling tests interoperability, **not** a valid price or current
municipality support. No independent comp or live-source valuation is certified.

For the host side of the PR gate, from the host's `plotlot/` Python directory:

```sh
uv sync --frozen --python 3.12 --extra dev --extra eval
uv run --no-sync pytest -q tests/contracts/test_engine_protocol.py tests/contracts/test_protocol_runtime_errors.py tests/contracts/test_openapi_snapshot.py
```

Regenerate only from the same checkout: in `plotlot/`, run
`uv run --no-sync python -m scripts.contracts.export_openapi --output ../artifacts/contracts/plotlot-openapi.json`;
in `byright/`, run `pnpm generate:plotlot-client` and `pnpm verify`.
After build, a workspace consumer can import the generated client, types and schema validator from
`@byright/contracts` and the source schema from `@byright/contracts/openapi.json`. The generated
client delegates I/O to the caller's transport; it does not start an engine, authenticate, or price.

The internal `@byright/workflows` package accepts the generated command and scoped observation
readers. Its offline example exercises one Palm Beach single-family build-to-sell screen through
the real property-sales adapter. Completed screen steps do **not** establish Local Truth or Legal
Capacity. The result reports candidate counts and redacted attempts, never a verified comp, price
or release. No public transport or endpoint is installed. See the [R5 workflow receipt](docs/plan/r5-workflow-migration.md).

The internal `@byright/workflows/record-candidate-screen` operation can append that redacted
result to a scoped, immutable PostgreSQL revision. This is a plaintext internal test path, not
authorization, private intake storage or a public run. For the required separate database check,
start a **local** Docker daemon, build the packages above, and run from `byright/`:

```sh
docker pull "$(node --input-type=module -e 'import { image } from "./packages/data/verification/owned-postgres.mjs"; process.stdout.write(image)')"
pnpm verify:storage
```

The first command fetches the digest-pinned verification image only if needed. The runner never
pulls an image or accepts a database URL. It creates its own volume/container on a random loopback
port, restarts PostgreSQL, verifies data and scope, then removes only its verified resources.
See the [R6 storage receipt](docs/plan/r6-candidate-storage.md) for the schema lineage and limits.

## Import boundary and migration map

The canonical domain files and four test/helper files under `packages/domain/` retain their original
bytes and relative paths from the isolated engine at `0b07921cf0d37df9ca1be9743e29a1af387cd795`.
For future patches compare against that source; do not maintain two divergent copies. The reduced
workspace and lockfile cover this slice only. R1/R2 reconciliation reports and test counts in
`docs/plan/` are **historical source-checkout evidence**, not tests run by this public workspace.
The [plan](.omo/plans/byright-agentic-land-intelligence.md) retains its scope; machine-specific paths in
published copies are replaced with logical names. Unimported paths in that plan describe future work.

- Included: domain schemas, identity, issued registry, support ledger, decision/projection contracts,
  already-public-test verification, five-county delivery requirements, generated host bindings and
  the bounded Palm Beach property-sales/evidence subset. See the [R3 contract receipt](docs/plan/r3-contract-migration.md).
- Not imported: raw leads, address/APN examples from uncertain provenance, live smoke inputs,
  individual real-lead fingerprints, historical evidence manifests, credentials, environment files or generated local state.
  Two domain test suites with potentially private examples stay in the protected source.
- Other data adapters, the wider evidence package, full workflow/evidence storage, retrieval, valuation,
  runtime harness and skills, evaluation, jobs, API, diagnostic UIs and product-host wiring are **not**
  yet migrated. They need separate source and fixture review; never replace an adjudicated real case
  with synthetic data and present it as equivalent evidence.
- New opportunity commands admit only the five targets below. Valid requests still return a typed
  `503 ENGINE_UNAVAILABLE`; San Diego and other out-of-scope new commands return `422 REQUEST_INVALID`.
  Historical read projections are untouched. Representation is not promotion; live adapter coverage
  still requires independent subject/neighbor proof.

Five targets: Miami-Dade, Broward, Palm Beach (including West Palm Beach), Mecklenburg and Gaston.
No San Diego activation or RentCast. Nothing here approves live comp evidence, prices or release.
For current work, use the [active deal evaluation goal](docs/goals/plotlot-land-deal-evaluation.goal.md),
[infrastructure-first execution order](docs/plan/infrastructure-first.md),
[PR repair ownership](docs/plan/pr-delivery-contract.md) and
[trace acceptance](docs/plan/trace-driven-verification.md).
