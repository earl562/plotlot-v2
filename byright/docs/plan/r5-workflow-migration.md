# R5 — candidate-only development-opportunity workflow

**Status:** Internal offline composition, not a customer analysis, authenticated API, or released harness. The PlotLot frontend and public create route were not modified. Valid public creates still stop at the host’s typed `503 ENGINE_UNAVAILABLE`; an offline observer of the generated create request never issues an accepted run.

## What moved and why

The protected engine at `0b07921cf0d37df9ca1be9743e29a1af387cd795` supplies `packages/workflows/src/development-opportunity{,-stages,-market-evidence}.ts`. The destination preserves the identity → local truth → legal capacity → program → market evidence order, early returns, stage-status summary and unpriced/review outcome. It does not copy the source’s arbitrary resolved-stage and readiness inputs, its full property/notes output, or its private test material. No other workflow barrel was imported.

A source-only regression probe passed a contradictory resolved identity, empty required lanes and a fabricated valuation-ready summary to the original executor: its market stage still completed. Separately, the R4 destination accepted a matching PCN with a contradictory sales-row street or municipality; both cases issued a neighborhood query. The additive corroborated-situs constraint now rejects those contradictions before discovery and preserves the existing R4 behavior when no independently supplied situs is available.

`@byright/workflows` validates the generated host command and reads narrow observations scoped by tenant, workspace, county, municipality, parcel and run clock. The executor compares one parcel observation with the submitted subject, matches the zoning observation to that parcel, matches a dimensional rule to the jurisdiction/district, and checks the requested program, use and unit count against that rule. This slice handles only a single-family, single-unit build-to-sell proposal in Palm Beach. It uses two fixed candidate lanes: land, then finished sale. Other strategies and discretionary proposals cannot enter that search. An identity-only request does not search; missing prerequisite fact families fail closed. The full market screen allows at most four sales requests, each response capped at 256 rows before adapter ranking. Failed, incomplete or oversized responses cannot contribute candidates. Missing transport cannot fall back to a network client.

`executionScope: candidate-screen-only` and `legalCapacityStatus: not-adjudicated` apply even when every screen step completes. The supplied observation readers are a private engine boundary, **not** evidence of source authority, rights, freshness, geometry, setbacks, ordinance applicability or support promotion. Completing the market stage means candidate discovery finished; it does not establish a valid transaction, product match, verified comp event, price, approval or release.

The four-request bound counts calls to the supplied adapter transport. It does not certify how a future live transport handles its own redirects or retries; the governed retrieval gateway must account for those before live activation.

## Observed traces

Direct Node import and invocation of the built package, using only invented observations, amounts and an offline transport:

| Input condition | Stage reached / terminal code | R4 subject / neighborhood reads | Land / finished-sale candidates |
| --- | --- | ---: | ---: |
| Contradictory parcel observation | identity / `identity-conflict` | 0 / 0 | 0 / 0 |
| Duplicate sales-subject rows | market evidence / `sales-subject-ambiguous` | 1 / 0 | 0 / 0 |
| Exact subject and eligible synthetic rows | market evidence / `candidate-review-required` | 2 / 2 | 1 / 1 |

Each case read one parcel. After the identity conflict there were zero zoning, rule, program or sales reads. After exact identity, the actual completed observation order was zoning, rule, program; the market trace records land subject, land neighborhood, finished-sale subject, finished-sale neighborhood. Ambiguity records only land subject. A wire status of `received` does not imply semantic acceptance. These traces contain no raw address, parcel number, seller/actor data, URL, price or evidence excerpt. In all three outcomes: zero verified comps, not adjudicated, unpriced, review, release blocked. This is not an independent property/price accuracy sample.

## Reproduction and limits

Run from `byright/`, with Node 24.23.0 and pnpm 10.23.0:

```sh
pnpm install --frozen-lockfile --ignore-scripts
pnpm verify
pnpm exec vitest run packages/workflows/tests
```

Precommit verification on December 8, 2026, based on destination `3d2e91d4e9b4cc21c3127f75c62b3f56983e6adb`: offline frozen install, generated freshness, strict builds (including the workflow tests), 126 public checks (28 workflow checks), and historical projection/ledger checks passed. The 90 historical / 110 candidate coordinates remained unpromoted. Lockfile SHA-256: `dc801c3811c87f54fc8a7de564f02dd9b3eae6f1119b336eb1c051ab98a09818`. The PR gate must separately bind the published commit; this baseline is not that commit.

No private fixtures, current provider access, customer state, RentCast, San Diego activation, approval bypass or frontend change. No persisted snapshots, transaction-event qualification, separate product evidence, analyst approval, geometry/spatial review, profile-based underwriting or acquisition range. The scope check is not authentication. No runtime call is bound to a durable run/revision, cancellation or replay; those integrations and an actual OpportunityHarness still have to be built. This receipt is not five-county support or release evidence.
