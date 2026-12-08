# Trace-driven delivery acceptance

User direction, 2026-12-08: prioritize useful behavioral evidence over test count. Applies to the five-county plan; does not weaken privacy, rights, independent adjudication or release gates.

For each change, state the user outcome, concrete failure it prevents, independent expected result, and cheapest check that detects it. Do not add tests for implementation wording, private call structure or self-authored outputs without a meaningful behavioral requirement. Reuse existing regression cases before adding another harness. A test count is not a product success metric.

Capture a redacted execution trace across parcel resolution, source attempts, semantic acceptance, comp discovery/exclusion, calculation inputs/outputs, review and rendered result. Include run/revision/tenant-scoped identifiers, causal stage/tool/attempt, source and parser versions, evidence links, input/output hashes, policy decisions, status/reason, duration and token/cost usage when available. Store only rights-permitted data; no secrets, owner contact details, hidden chain of thought or unrestricted raw model context. Trace unavailable metrics as unavailable, not zero.

Use traces to reproduce failures and localize the first incorrect transition. Derive regression cases from observed failures and explicit critical invariants. Traces are observations, not the correctness oracle: independently adjudicated parcel/comp labels and financial benchmarks determine expected results. An entirely consistent trace can still analyze the wrong property.

Measure per municipality, strategy and comp lane: wrong-record false accepts; Verified Comp precision; discovery recall against independently labeled eligible sets; justified abstention and priced success separately; citation/replay linkage; acquisition-range deviation against predeclared qualified-review tolerances; reviewer corrections; p50/p95 stage and end-to-end duration; model/provider cost per correctly completed priced analysis. State sample sizes, denominators, unknown ground truth and confidence limitations. Do not declare population-wide accuracy from a small passing cohort.

Every milestone supplies one representative successful trace, relevant adversarial/failure traces, independent comparison results, known gaps and the resulting product behavior through PlotLot. Retain fast invariant/unit tests for arithmetic, access, status transitions and dangerous boundaries; use integration/replay/user-surface checks where those are the actual failure surface. Batch expensive suites at meaningful boundaries; keep focused feedback during edits. Do not create testing infrastructure unrelated to the next required user outcome.

Current implementation note: observability currently reports event count and agent names; the richer trace/evaluation system is planned, not yet verified as implemented. Trace instrumentation and replay metrics must be connected to real run paths, not emitted only by test doubles.
