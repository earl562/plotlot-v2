# R2: five-county candidate inventory

Implementation commit: `0445713c31c75e0feb24b1a411fadd58b0ed01f6` (on R1 `6ce9d2b`). Files: `packages/domain/src/support-coordinate.ts`, `packages/domain/src/support-ledger.ts`, and `packages/domain/tests/support-ledger.test.ts`. This report is the only additional file.

`buildInitialSupportLedger("five-county-candidates")` returns 110 unique coordinates spanning 11 lanes and the unchanged 10 workflow/fact-family pairs. Charlotte belongs to Mecklenburg; Gastonia belongs to Gaston. All rows start unsupported with empty receipt arrays. The exported inventory is `FIVE_COUNTY_CANDIDATE_LANES`. The default builder and legacy catalog retain 90 rows and nine lanes respectively. The paired `productContractProjectionHash()` remains `ab82ad9aaebc10b32535ae89556f772827b00b72ef90a55cec2553b0ddab033f`.

## Verification

Commands below used the pinned wrapper `npx --yes --package=node@24.23.0 --package=pnpm@10.23.0 --call '<command>'`.

| Command | Observed result |
| --- | --- |
| RED: `pnpm exec vitest run packages/domain/tests/support-ledger.test.ts` before implementation | 2 failed, 7 passed: “to have a length of 110 but got 90”; valid Charlotte/Mecklenburg row “expected false to be true”. |
| GREEN: same focused command | 9 passed. Includes mismatch and San Diego rejection, default promotion denial, and rebound rejection even with Mecklenburg explicitly enabled. |
| `pnpm exec vitest run packages/domain/tests` | 5 files, 60 tests passed. |
| `pnpm typecheck` | Passed, including web. |
| `pnpm test` | Exit 1. 120 files passed, 1 failed; 489 tests passed, 8 failed, 11 skipped. Relative to the R1 baseline: two new passes; same eight failures and eleven skips. |
| `pnpm test:baseline` | Run separately since the primary command short-circuited. 8 passed. |

All eight failures were in `packages/testing/tests/task-evidence-runner.test.ts` and matched the known Task 37 Docker-inventory failures (Docker daemon unavailable; no host service changes):

1. records broad cleanup inventory and rejects Task 37 runtime residue
2. does not persist private-looking Task 37 platform temp names
3. persists only sanitized Task 37 identifiers from host process inventory
4. classifies only portable PID-tree descendants and tolerates child exit races
5. excludes private host identity and paths from Task 37 listener inventory
6. inventories a leased peer listener but rejects an owned rollback listener
7. enumerates but exempts only the real active Task 37 temp root
8. runs isolated actual registered Task 37 scenarios and cleans setup failures

The eleven existing opt-in skips were the Miami-Dade, Broward, Palm Beach, Mecklenburg, Gaston and San Diego parcel endpoint checks; Charlotte zoning; FEMA flood zones; the registered official source-path probe; Docker Postgres persistence; and tenant persistence rollback after real PostgreSQL failure.

## Limits

This does not activate North Carolina support or add end-to-end pricing. No issued receipts, public registries, default promotion permissions, customer opportunity schemas, generated host contracts, adapters or UI were changed. No live source was queried.
