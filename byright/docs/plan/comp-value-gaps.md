# Comp-to-acquisition gaps found during R8 integration

Read-only discovery at `abfb8354899deb595d478a2ebdedb8b44ec79983`. Not implementation,
real-source accuracy proof, approval of a comp, or a county-release decision.

## Current break

`packages/workflows/src/development-opportunity-market-evidence.ts` reduces sale rows to candidate
counts. `packages/domain/src/opportunity-contract.ts` echoes a supplied `proposedCeilingCents`;
it does not calculate acquisition economics. Neither is a priced result.

`packages/data/src/palm-beach-property-sales-results.ts` marks product similarity as a match for
any resale when maximum allowed units is one. That does not establish the candidate's product at
sale. The host's `plotlot/src/plotlot/pipeline/comps.py` accepts missing/malformed/future dates in
its date helper, infers arm's-length from price, and infers one unit from year built. Do not use
these helpers as transaction/product qualification. The preserved source's fixed unit costs and
top-two blend, or the host pro-forma fallback from missing finished comps to land value, cannot
establish a defensible offer ceiling.

## Next value-producing domain increment

Preserve scrubbed deed events and rejected/ambiguous reasons instead of only counts. Bind analyst
inclusions/exclusions to subject, program, lane, independent transaction, sale-time product evidence
and packet hash. Require at least two independent approved transactions in every required lane,
or the acquisition profile's stricter minimum. Changed evidence invalidates an approval; duplicate
parcel rows on one deed do not increase the independent count.

Keep four separate values: as-is land range, finished sellout, residual land value, and maximum
supportable acquisition range after profile/financing constraints. Compute in deterministic integer
money units with explicit costs, profit basis, risk and sensitivity assumptions. Missing evidence
means unpriced, not zero; an evidenced nonpositive residual means economic no-bid. Release still
requires a different qualified principal on the exact revision. Palm Beach is a wiring pilot only;
the user-approved five-county scope is unchanged.

## Independent arithmetic oracle (synthetic, not market evidence)

- Subject 6,000 sq ft; land sales $100,000/5,000 sq ft, $132,000/6,000 and $168,000/7,000:
  interpolated quartiles of normalized values give $126,000 / $132,000 / $138,000.
- Equally comparable finished homes $580,000 / $600,000 / $620,000 yield sellout quartiles
  $590,000 / $600,000 / $610,000.
- One proven buildable home, $350,000 explicit non-land costs and $50,000 required return yield
  residual $190,000 / $200,000 / $210,000. An explicit $195,000 financing ceiling caps the final
  range to $190,000 / $195,000 / $195,000. Profit is deducted once.
- An added evidenced $10,000 cost reduces the uncapped residual by exactly $10,000. Removing an
  approval or leaving only one independent transaction in a required lane yields no price range.

## Public source facts and unresolved prerequisites

[PBC QSALES metadata](https://gis.pbcgov.org/arcgis/rest/services/Parcels/QSALES/FeatureServer/0)
uses a text PRICE and a two-character INSTRUMENT deed type, not a unique recording number.
Use an exact currency parser and a corroborated clerk ID or county/book/page locator; do not
simply swap this URL into the general parcel parser. This layer lacks sufficient sale-time living
area, unit-count and completion evidence for a finished-product comp.

[Florida's 2026 sale-file layout](https://www.floridarevenue.com/property/Documents/2026SDFSummaryTable.pdf)
and [transfer-code dictionary](https://www.floridarevenue.com/property/Documents/salequalcodes_aft01012026.pdf)
distinguish at-sale vacant/improved status and transaction qualifications, including repeated full
consideration on multi-parcel deeds. Use the dictionary applicable to the record vintage, not an
inferred local `Q` mapping. Public access alone does not settle retention, redistribution or replay
rights. Those rights, independent product evidence, labeled discovery/qualification cohorts and
sale-level human approvals remain unverified. Do not publish owners or private leads as fixtures.
