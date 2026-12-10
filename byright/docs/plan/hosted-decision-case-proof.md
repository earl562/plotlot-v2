# Pricing-case execution evidence

At `c074a9b2016c3fb27f618fc5a489f049aa5faaf0`, the [complete hosted run](https://github.com/earl562/plotlot-v2/actions/runs/48190410871/job/147916435468) reported exactly 32 registered and 32 passing synthetic decision cases. Independent internal valuation review matched 279 quartiles over 93 synthetic scenarios. Neither receipt measures real-market accuracy.

At `1ede15649161f36ca9524ec662df1c1f1b219e70`, the diagnostic filtered out the wrong-product comp case without changing any pricing code or threshold. The [hosted job](https://github.com/earl562/plotlot-v2/actions/runs/48191058090/job/147918667107) failed with `Missing, duplicate or unsuccessful required case: withholds acquisition range for wrong-product` and exit 1. Both preview checks passed: preview availability alone would have missed the regression.

Repair `75333ad0ebb070126ddae22880fe53b7ea45a990` removes the filter and retains the requirement to execute every registered case. This evidence complements the [missing-metric proof](hosted-evaluation-transport.md). It is not approval to disclose a price or a substitute for a rights-cleared, analyst-reviewed parcel through the existing UI.

The exact-head PR gate subsequently confirmed the repair on draft PR #24: current head matched the SHA above, required check passed, zero unresolved threads and no reported failures. No review decision had been issued. This closes the omitted-case diagnostic, not the independent review or release gate.
