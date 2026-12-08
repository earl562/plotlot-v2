# Hosted missing-metric rejection

Protects the operator's decision to trust a completed evaluation: absent required measurement must not become a passing gate. This probe is not a real-parcel, retrieval, yield or pricing benchmark.

`plotlot/tests/eval/verify_gate_transport.py` runs the real MLflow evaluator, deterministic scorers and `scripts/ci_eval_gate.py` entrypoint. It supplies one explicitly synthetic case, isolated temporary SQLite tracking and denied external sockets. No evaluator output is mocked. The only negative-mode change removes the municipality scorer before evaluation; the actual process exit propagates without negation or `continue-on-error`.

Local primary run: complete exit 0 (1.862s); omitted municipality exit 1 (2.278s). Independent reviewer repeated both: exit 0 (2.304s), exit 1 (1.906s). Timings describe this probe only; provider/model calls are absent, local compute cost unmeasured. These are not product latency or valuation accuracy measurements.

Diagnostic candidate `4cfac1d0fdbe914c15cfe2a2fc5c582d43a0242e` invoked the omission mode directly in the ordinary branch-targeted GitHub job. [Actual failed job](https://github.com/earl562/plotlot-v2/actions/runs/48188879254/job/147911147702) returned:

```text
THRESHOLD FAILED: municipality_match/mean missing from results
Quality Gate — synthetic-transport: FAILED
Process completed with exit code 1.
```

The two preview checks passed while the foundation job failed. The coordinator inspected the failed job's logs before removing the injection. No test expectation, threshold or protection was weakened; the correction restores the complete scorer set. The permanent workflow keeps the actual positive CLI transport run plus negative predicate regression tests. Record the repaired head's hosted result separately after it finishes.

Repaired head `e5db74346d8fd45d0516d88c67258dadb62b598a`: [the actual foundation job passed](https://github.com/earl562/plotlot-v2/actions/runs/48189235166/job/147912378552), as did both preview checks. Exact-head PR gate verified zero failing checks and zero unresolved review threads. PR #24 remains draft. This closes the scoped hosted missing-metric demonstration, not missing-case or real-deal acceptance.

Still required: registered real-case cohorts, denominator/missing/skipped-case validation, critical-case overrides, source freshness and qualified review, actual pipeline outputs, priced success and independent arithmetic tolerances. A passing synthetic metric average is not evidence of any of those. No merge, deployment or human release approval is implied.
