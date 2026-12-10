# R1 reconciliation report

Status: documentation reconciled; no runtime, county promotion or production claim. The [inventory and next code task](five-county-reconciliation.md) separate what exists at 27bb90f from what requires current proof. The approved source plan was copied byte-for-byte, without importing other dirty paths. ADR 0018 preserves its original decision; its dated supersession and the execution goal identify the existing PlotLot host, the five target counties and the priced first-release gate.

Verification: compare the two plan files with `cmp`; inspect the staged documentation diff with `git diff --cached --check` and scan the active goal/ADR for geography, host, pricing, RentCast and historical precedence. Historical references remain intentionally in the copied plan's completed task wording, ADR 0017, Task 2 governance checker, San Diego adapters and generated host contract. Do not edit past receipts to make current checks green.

Independent baseline run reported by the coordinating agent: frozen install and typecheck passed using Node 24.23.0 and pnpm 10.23.0. Full unit run: 487 passed, 8 failed, 11 skipped; the eight failures were attributed to Task 37 Docker cleanup. See local run log `.superpowers/sdd/byright-agentic-land-intelligence/baseline-tests.log`. These are baseline results, not five-county or paired-host acceptance. R1 itself executes no providers or credentialed tests. Next: test the isolated candidate-ledger expansion described in the inventory; real DB, host parity, priced evidence and independent approvals remain open.

## R2 ownership and dependency

Own only `packages/domain/src/support-coordinate.ts`, `packages/domain/src/support-ledger.ts` and `packages/domain/tests/support-ledger.test.ts` for the candidate expansion. Keep existing exported legacy lanes, promotion request parser and default projection unchanged; provide an explicit five-county inventory option on the shared builder with separate candidate validation. Reuse the same workflow definitions and row construction. Existing issued-registry and projection tests are read-only regressions; never change their expected digest to force a pass. Any paired-host or release-path change is a separate task.

Additional independent baseline: `pnpm test:baseline` passed 8/8. Docker's daemon socket was unavailable; no host service was changed.
