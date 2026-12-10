# R7 prerequisite: PlotLot workspace admission

Scope: only `GET /api/v1/analyses?workspace_id=<host UUID>`. This is a host read boundary,
not authenticated engine execution, a frontend launch, or evidence of a price or county qualification.
The eight generated engine operations and their unavailable runtime contract are unchanged.

Both settings modes require a verified Clerk user bearer token on this route. The signed organization
is not the host workspace ID. In a transaction scoped to the requested workspace, PlotLot checks the
exact workspace, Clerk subject, and Clerk organization against a persisted grant and uses its role,
not the signed role. A shared row lock keeps concurrent grant edits/revocation from changing that
decision before the route has read its rows in the same transaction. The endpoint requires the
server-issued admission; mounting the router without it does not make the route public.

Host Alembic `016_member_clerk_org` (parent `015_leased_jobs_outbox`) matches the already-existing
nullable model field and index. It does not bind existing grants: a trusted provisioning process
must establish each organization explicitly. Run the API as a non-owner without superuser or
`BYPASSRLS`. This increment does not provide provisioning, migrate other legacy routes, relax
global middleware, change the frontend, or install ByRight's R6 schema into the host database.

## Verification

Base `a3aa8b028066aebbd62c75700b4e9af0f897f4eb`; Python 3.12.13, uv 0.11.7;
`plotlot/uv.lock` SHA-256 `8f7f05b58dc78dfb5c271726d71b4b77242215f2f05dabd2fed3cddbf0a47bd2`.
From `plotlot/`, install `uv sync --frozen --python 3.12 --extra dev --extra eval`. The verification
fixture accepts no database address. Use a local Unix Docker context with the pgvector image already
present; the CI pull is explicit and the test uses `--pull=never`. It identifies its own labeled
container, tmpfs and random loopback port, compares the database's cluster ID inside/outside Docker,
applies actual Alembic migrations, verifies the application role/RLS, and checks removal by label.
No customer data, external JWKS or provider credentials are needed.

```sh
docker pull "$(uv run --no-sync python -c 'import runpy; print(runpy.run_path("tests/security/owned_workspace_postgres.py")["IMAGE"])')"
uv run --no-sync pytest -vs tests/security/test_workspace_admission.py
```

Local runs used this clean environment for each pytest invocation:

```sh
offline_pytest() {
  env -i PATH="$PATH" HOME="$HOME" TMPDIR="${TMPDIR:-/tmp}" PLOTLOT_ENVIRONMENT=test \
    MLFLOW_TRACKING_URI=sqlite:///:memory: PLOTLOT_USE_CODEX_OAUTH=false UV_OFFLINE=1 \
    DATABASE_URL=postgresql+asyncpg://blocked:blocked@localhost:1/blocked \
    .venv/bin/python -m pytest "$@"
}
offline_pytest -vs --tb=short tests/security/test_workspace_admission.py
offline_pytest -q --tb=line -m 'not live and not integration and not e2e' tests/unit
offline_pytest -q --tb=short tests/contracts tests/storage/test_migrations.py \
  tests/security/{test_clerk_auth,test_service_principals,test_admin_authorization,test_release_separation,test_tenant_isolation}.py \
  -k 'not omitted_application_predicate and not request_session_sets_transaction and not persisted_membership_overrides'
```

The socket guard blocks external HTTP connections. Test JWTs use a fresh signing key and offline
JWKS. Neither the broad suite nor head checks were pointed at an existing database. Three legacy
tenant tests hardcode port 55432 and were expressly deselected; the full integration, storage,
job, release-DB and live-provider suites were not run. The broader unit command originally used
`127.0.0.1:1`: 1,882 passed and one health test rejected the displayed hostname. Re-running with
the still-unavailable `localhost:1` gave 1,883 passed; no health code or expectation changed.

| Local receipt under ignored `.omo/evidence/r7-workspace-admission/` | Observable |
| --- | --- |
| `red-migration.log` | Migrated 015 catalog lacked the model's organization column. |
| `red-valid-member.log` | With 016 alone, a mapped viewer with a properly signed org token got 403 rather than 200. |
| `red-malformed-exp.log` | Invalid signed NumericDate escaped the verifier as a Python type error. |
| `red-unconfigured-jwks.log` | Substituting the base commit's key refresh method in a test-only process made the offline no-fetch assertion fail. No production file was changed for this proof. |
| `workspace-final.log` | Nine tests passed: unmapped historical row retained, two auth modes, own row only, request-local privileges from persisted role, concurrent role edit blocked, same physical connection unscoped afterward, post-delete denial, isolated router denied, missing JWKS URL returns 401 without invoking the key fetcher. |
| `workspace-final.log` | Missing, malformed, expired or non-user tokens denied; absent/wrong organization, wrong subject, sibling workspace, unmapped/invalid grant and ambiguous scope denied. Analysis SELECT privilege was removed during negative requests, so a data read could not silently succeed. |
| `host-final.log` | 151 contract, auth, migration-graph and safe tenant tests passed; 3 fixed-port tests deselected. |
| `unit-final.log` | 1,883 unit tests passed. |
| `host-lint.log`, `lint-owned.log`, `format-owned.log` | Host source/test Ruff lint and owned-file lint/format passed. |

The next runtime step needs a trusted workspace selector and an authenticated, revision-bound host
command into the actual engine. A successful analysis list is not a substitute for either.
