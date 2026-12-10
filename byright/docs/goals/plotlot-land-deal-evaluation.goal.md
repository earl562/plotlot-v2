# /goal PlotLot land deal evaluation and evidence-driven improvement

Replacement approved December 8, 2026, based on the user's pasted goal and six reference diagrams. The user deleted the old native Goal and explicitly authorized starting this one. This replaces the old 57-task completion contract; completed work remains reusable evidence.

## Objective

Build and continuously improve PlotLot as a land-development acquisition and underwriting harness. Given a parcel and investment strategy, help an investor decide **whether to pursue it, what can plausibly be built, what the investor can pay under stated assumptions, and what must be verified before committing capital.** Support both entry points: evaluating a parcel the investor supplies and screening acquisition candidates against the investor's criteria.

Deliver a reproducible deal memo. Establish parcel identity, governing jurisdiction, source dates, applicable zoning and known site constraints. Distinguish sourced facts, investor inputs, estimates and unknowns. Use versioned, deterministic code for development yield, project costs, financing and residual land value. Show which constraint controls yield, which assumptions drive the offer and which open questions could reverse the decision. Preserve supported findings when one conclusion must be withheld.

Build the software factory around this outcome. Inspect the existing checkout and reuse working infrastructure. For every meaningful change, name the investor decision or operator workflow it improves, define acceptance criteria, reproduce the baseline, make the smallest complete change and compare results on the same cases. Record quality, cost and latency. Require human review for production promotion and external acquisition outreach.

## Build plan: zoning and density first

**Primary customer question:** “What rules apply to this parcel, and how many units do those rules allow?” ByRight must answer that question on its own merits, even when physical fit or land pricing cannot be completed. This is land evaluation. Lead sourcing, CRM, development comparisons and outreach are downstream, not the first product.

**First customer result:** An evidence-backed **Zoning & Density** card in the existing PlotLot analysis page. It shows the verified parcel and planning authority, applicable district and overlays, whether the selected use is by right, the statutory density or lot-based limit, and the resulting by-right unit cap **if calculable**. Separately show preliminary site yield, or why it cannot be estimated. Every material rule has its effective date, citation, source snapshot and computation basis. Show what the customer can rely on today and what remains unresolved.

| Result | Exactly what it means | Do not confuse it with |
| --- | --- | --- |
| Governing authority | Authority that governs the proposal; resolve municipal, county, split-area or other applicable authority as needed | Mailing city or centroid lookup |
| Applicable zoning | Parcel-specific district and controlling overlay/rule versions as of the run date | A map label without an accepted effective rule |
| Allowed use | By right, prohibited, discretionary, or unverified for the proposed product | Density entitlement or development approval |
| Density and legal unit cap | Published density or other unit rule, its applicability, area basis, rounding method and any binding unit limit | Buildable layout, market demand or underwriting |
| Preliminary site yield | Supported concept-level unit count or range from geometry, access, parking and other evidenced constraints | Permit approval, a surveyed design, or the legal cap itself |
| Acquisition economics | Conditional downstream comparison and residual budget based on the supported program and approved evidence | The headline land-use answer, or a number to fill an unknown |

**Example of honest partial output:** “Planning authority: verified. Base district: evidence available. Overlay applicability is unresolved. By-right unit cap: not yet verified. Next check: confirm which overlay applies to this full parcel.” A separately verified parcel area remains visible. Never convert unknown, unsupported, or missing into zero or a refusal on unrelated facts.

### Phases and exit evidence

| Phase | Build in this order | Exit condition |
| --- | --- | --- |
| **0. Reconcile the branch and prove the analysis path** | Use the existing PlotLot page, signed workspace, engine and reviewed stores on the current draft PR. Pin the exact branch head, source permissions, manifests and known failures before editing. | The signed browser starts and recovers exactly one run after a restart. Another workspace cannot read it. Log the run, revision, dataset and evidence references without leaking private source records. |
| **1. Resolve the legal location** | Resolve canonical parcel ID and full footprint before checking municipality or planning authority. Persist versioned authority, source dates, geometry/CRS and overlap facts. | Miami-Dade positive case, misleading postal city, wrong similarly named parcel, split boundary and missing authority. A conflict or split not independently resolved cannot silently route to one jurisdiction. |
| **2. Deliver verified zoning and density** | Resolve district, relevant overlays and effective governing rules. Implement one independently reviewed Miami-Dade municipality/product ruleset: use classification, density basis, dwelling-unit limits, precedence, exceptions and rounding. Surface the result in the existing UI. | A rights-cleared real parcel has a reviewer-reproducible zoning/use/units answer. Render the source and calculation beside the output. Rule conflict, unknown overlay, unverified area basis, stale effective date and a deliberately wrong jurisdiction must each block only the dependent result. Report correct positives separately from abstentions. |
| **3. Show preliminary site fit** | Apply parcel dimensions, setbacks, frontage, access, parking and mapped constraints to a simple buildable envelope. Compare no more than two plausible by-right concepts in the pilot. | For each concept show why it fits, why it does not, or which input blocks confirmation. Demonstrate a case where legal density and physically plausible yield differ. Never imply a permit or professional site determination. |
| **4. Add comp-backed underwriting** | Connect the supported concept to independently verified land and finished-product comps, reviewed costs/financing and deterministic low/base/high economics. Keep the visible zoning result independent of this stage. | A reviewer can inspect selected and rejected comps, reproduce the price math and see the binding assumption. Missing cost, wrong comp lane, stale approval, or incomplete retrieval withholds price. Price release requires the existing distinct-principal controls. |
| **5. Prove adaptive diligence and expand** | Let the agent rank unresolved questions, choose permitted checks and update affected outputs when approved evidence arrives. Prove with a bounded fixture event before enabling an opt-in live watch. | Source outage, restart, and new evidence exercises produce traceable, non-duplicated revisions. Then qualify Broward and West Palm Beach in order; keep Mecklenburg and Gaston in the original release scope. Do not use this zoning milestone to bypass the full priced-release gate. |

**First implementation slice:** Phases 0–2 through the existing UI, starting with the Miami Gardens discovery candidate only if it qualifies. If the first municipality's authoritative rules or a candidate's evidence cannot be cleared, document exactly what is missing and pursue other permitted Miami-Dade candidates. Do not invent a positive case, change pilot order, or build underwriting in place of the missing legal answer.

### Zoning-first architecture

```mermaid
flowchart LR
    UI["Existing PlotLot analysis page"] --> API["Signed workspace API"]
    API --> H["OpportunityHarness: durable run and revision"]
    H --> A["Evidence agent: propose next checks"]
    A --> G["Approved-source gateway"]
    G --> S["Versioned geometry, maps, ordinance and reviews"]
    S --> R["Deterministic authority and rule resolution"]
    R --> D["Use, density basis and by-right cap"]
    S --> F["Physical fit and concept envelope"]
    D --> F
    H --> P["Versioned result projection and proof links"]
    D --> P
    F --> P
    P --> UI
    F --> U["Comps and residual price, downstream only"]
    U --> X["Qualified review and exact-revision price release"]
    X --> P
```

Keep a source record (publisher, jurisdiction, document/layer, official link or permitted reference, version, effective/captured dates, digest, rights), an accepted claim (subject, exact span, dependencies, reviewer/status), and a result (value, units, evidence, calculation inputs, rule version, blockers) as distinct records. The model can propose evidence and explain it; it cannot decide an effective rule, calculate an authoritative cap, or promote coverage. Published zoning and density never depend on pricing data. Pricing may depend on confirmed yield; refreshes update the affected dependency and do not silently change historical results.

### Proposed YAML: first ticket and acceptance contract

```yaml
goal: byright_zoning_and_density_first
mode: private_review
approved_pilot_order:
  - {county: Miami-Dade, municipality: independently_verified}
  - {county: Broward, municipality: independently_verified}
  - {county: Palm Beach, municipality: West Palm Beach}
retained_release_scope: [Mecklenburg, Gaston]
primary_result:
  fields: [parcel_identity, governing_authority, effective_district, overlays,
           proposed_use_status, density_rule, area_basis, by_right_unit_cap]
  use_states: [by_right, prohibited, discretionary, unverified]
  result_states: [verified, blocked, unsupported]
  missing_numeric_result: null
  require_versioned_source_and_effective_date: true
secondary_results:
  physical_fit: requires_supported_geometry_and_site_constraints
  price: requires_supported_program_and_approved_pricing_evidence
qa:
  positive: [rights_cleared_real_parcel, independent_rule_reproduction]
  critical_negative: [wrong_parcel, wrong_jurisdiction, unresolved_overlay,
                      wrong_area_basis, wrong_rounding, stale_rule, conflicting_rules]
  compare_separately: [legal_cap, physical_yield, price_eligibility]
  required_runtime: [signed_browser, restart_recovery, tenant_isolation, deterministic_replay]
  allow_county_wide_promotion: false
  allow_unapproved_price_or_outreach: false
```

### Pseudocode: return the zoning answer independently

```text
evaluate_zoning(request, run):
    subject = confirm_exact_parcel_and_full_geometry(request, run.permitted_sources)
    if not subject.verified:
        return blocked("parcel_identity", subject.reason)

    authority = resolve_governing_authority(subject, run.as_of)
    if not authority.verified:
        return project(verified_facts(subject), blocked("authority", authority.reason))

    evidence = load_permitted_effective_rules(subject, authority, run.as_of)
    zoning = resolve_district_overlays_and_precedence(evidence)
    use = classify_proposed_use(zoning, request.product)
    if not zoning.complete_for(request.product) or use.is_unverified:
        return project(verified_facts(subject, authority, zoning, use),
                       blocked("density", next_material_verification(evidence)))

    # A use can be resolved without having a numerical density answer.
    if use.is_prohibited or use.is_discretionary:
        return project(zoning, use, no_by_right_scenario_for_this_use())

    basis = resolve_rule_specific_area_and_rounding(zoning, subject, evidence)
    if not basis.verified:
        return project(zoning, use, blocked("unit_cap", basis.reason))

    cap = apply_versioned_density_and_unit_limits(zoning, use, basis)
    publish_zoning_card(zoning, use, cap, cited_calculation_trace())
    queue_optional_site_fit_revision_if_evidence_supports_it(run, subject, cap)
    # No physical count or price is inferred from cap alone.
```

Do not apply a generic units-per-acre formula. A ruleset may use another denominator, per-lot controls, a specific rounding convention or concurrent constraints; apply only the validated rule for the proposal. Replay must reproduce the same rule selection, inputs, output and reason codes from recorded evidence with fresh networking/model calls disabled.

### First review checklist

- [ ] Freeze one permitted Miami-Dade parcel, one proposal, an as-of date, and independent expected authority, zoning, use and cap.
- [ ] Demonstrate the existing page resolves the parcel, opens the rule source and reproduces the calculation; distinguish legal cap from physical yield.
- [ ] Inject the countercases above and verify withheld dependent outputs, preserved independent facts and an actionable reason.
- [ ] Run signed browser, restart and access tests plus independent arithmetic and rule-precedence tests. Capture exact commits, rights-reviewed snapshot IDs, elapsed time and completion/abstention counts.
- [ ] Only then advance to Phase 3 buildable fit. Do not describe this as a released land bid or ready county coverage.

## Retained product decisions

- PlotLot's existing frontend, domain, navigation and authentication remain the product host. ByRight is its governed engine, not a competing frontend.
- First-release counties: Miami-Dade, Broward, Palm Beach (including West Palm Beach), Mecklenburg and Gaston. No new San Diego activation. Promote support per municipality/property/strategy lane, not by county label.
- Accurate independently verified comps and defensible low/base/high acquisition pricing are core first-release value. Candidate counts, an input ceiling, an AVM or a permanently unpriced screen cannot satisfy successful acceptance cases.
- Use official public sources and separately permitted product evidence. RentCast stays disabled. Free tiers/open-source before revenue; no paid activation or assumed data rights.
- Separate completed-sale transaction evidence from at-sale product evidence. Deduplicate sale events, record exclusions and require at least two distinct analyst-approved verified comps per required priced lane, plus similarity/recency/geography/sufficiency rules.
- Version complete cost/financing profiles and approved assumptions. Separate market value, residual acquisition budget and recommended offer. Check deterministic calculations against independent oracles with predeclared tolerances.
- Missing, stale, conflicting, insufficient or unauthorized evidence withholds dependent conclusions, not unrelated supported findings. A missing price is not zero. Discretionary variance/rezoning/subdivision hypotheses remain unpriced investigation.
- Exact-revision analyst comp/retrieval approval and distinct-principal release remain mandatory. Material changes invalidate affected approvals. No autonomous offers, outreach, approvals or capital commitments.

## Pilot sequence — approved December 10, 2026

**Miami-Dade first → Broward second → West Palm Beach third.** The first priced workflow is a small residential infill acquisition, not a county-wide rollout. Mecklenburg and Gaston remain in first-release scope after the three South Florida pilots; this changes execution order, not the five-county release gate. Preserve the already-working Mecklenburg GIS controls as regression evidence, not as the first pricing pilot. West Palm Beach means the governing municipality, not every Palm Beach County parcel with a West Palm Beach postal address.

| Order | First work to prove | Before advancing |
| --- | --- | --- |
| **1. Miami-Dade** | Choose one independently reviewed, rights-cleared real parcel and identify its actual city or unincorporated planning authority. Start by screening the existing Miami Gardens mismatch candidate for provenance and relevance; it is not approved evidence or a selected acquisition. Use the actual municipality's effective rules. | Existing PlotLot page yields a reproducible, reviewed memo and a defensible price range for a valid case. Wrong jurisdiction, insufficient/wrong-product comps, and missing material costs each block the dependent recommendation. Fix or document a real external prerequisite instead of promoting a different lane by default. |
| **2. Broward** | Select one municipality and parcel; reuse the shared contracts, not Miami-Dade code rules. Independently validate the planning boundary, ordinance, market comparables and local cost assumptions. | Reproduce the positive and critical negative cases with Broward evidence. Add at least one check that catches a Miami-Dade rule or comp leaking across the boundary. |
| **3. West Palm Beach** | Reuse the Palm Beach identity/sales adapter only after verifying its rights and fitness. Prove the subject is under the City of West Palm Beach's planning authority and independently verify recorded sales and product at sale. | Same memo and replay gates, using city-specific zoning and rights-cleared evidence. Never substitute Palm Beach County's unincorporated assumptions. |

Bounded source research for later lanes may happen without promoting them or diverting the first milestone. Do not buy data, activate paid services, reuse licensed evidence outside its rights, or publish private parcel/lead records. If no eligible Miami-Dade parcel or comp evidence is available, record precisely what is missing and continue safe infrastructure and replay work; explicitly confirm any proposal to reorder the pilots.

### What the investor gets

The analysis page opens with **Zoning & Density**. The downstream deal memo adds **Pursue / Investigate / Pass**, the main reason, what could reverse that disposition, and the lowest-cost useful next diligence step. Mark recommendation status explicitly: a blocked conclusion is **Investigate**, not a finding that the deal fails. Distinguish ordinance-based capacity, physical fit and financial feasibility. Show market value separately from residual acquisition budget and recommended offer; display a low/base/high range only after its exact evidence and assumptions have been approved for release. If pricing is blocked, say which evidence blocks it and still show valid independent facts.

The agent owns a review queue, not approvals: show missing evidence, propose candidates with exclusion reasons, and explain what changed when a source or assumption is refreshed. Re-run only the affected stages and invalidate approvals tied to the superseded revision or an input it depends on. Use snapshot-backed replay with model/network off; new retrieval creates a new revision. Never send outreach or submit an offer automatically.

### Pilot contract (proposed configuration)

```yaml
pilot_order:
  - {county: Miami-Dade, municipality: independently_verified, workflow: small_residential_infill}
  - {county: Broward, municipality: independently_verified, workflow: small_residential_infill}
  - {county: Palm Beach, municipality: West Palm Beach, workflow: small_residential_infill}
retained_release_scope: [Mecklenburg, Gaston]
promotion_unit: municipality_parcel_type_strategy
require_for_price:
  - verified_governing_authority
  - applicable_ordinance_and_feasible_program
  - approved_independent_comp_sets
  - versioned_costs_and_financing
  - independent_arithmetic_oracle
  - exact_revision_distinct_principal_release
critical_negative_cases:
  - wrong_jurisdiction
  - wrong_product_comp
  - duplicate_sale_event
  - insufficient_verified_comps
  - missing_material_cost
  - changed_evidence_invalidates_approval
release_defaults:
  publish_customer_price: false
  enable_external_outreach: false
  promote_unverified_lane: false
```

```text
evaluate(parcel, strategy, scope):
    subject, authority = resolve_from_accepted_evidence(parcel, scope)
    if not authority.verified:
        return investigate(known_independent_facts(subject), missing_authority_step)
    program = derive_by_right_and_physical_fit(subject, authority, strategy)
    gaps = validate_dependencies(program, comps, costs, financing, rights)
    if gaps:
        return investigate(accepted_findings(subject, program), prioritize_next_step(gaps))
    range = deterministic_residual_range(program, comps, costs, financing)
    if not release_approved_for_exact_revision(range.evidence_and_inputs):
        return internal_review_only(range, investor_view_without_price)
    return released_memo(disposition, range, evidence, reversal_conditions)
```

## Agent-led diligence: the deal analyst loop

**The product is an analyst that makes progress on a deal, not a wizard the investor has to drive.** Start with "evaluate this parcel against my saved buy box." The agent researches permitted evidence, chooses which open question to resolve next, and comes back with a supported recommendation or a precise request for help. Reliable single-parcel analysis in Miami-Dade is the prerequisite for lead-batch screening, always-on market watch, or broader connectors. Retain the approved South Florida order.

### What the analyst owns

| Moment | Agent action | Investor-visible result |
| --- | --- | --- |
| **Frame the deal** | Load the authorized buy box, return hurdle, project type, offer/asking price if provided, and earlier evidence. Plan around the question the investor is trying to answer, not a fixed checklist of every conceivable fact. | “Evaluating this as small residential infill using your stated hurdle. No asking price was provided.” Never invent an input. |
| **Investigate** | Within an enforced budget and approved sources, prioritize a question that can reverse the disposition. Start with canonical identity and governing authority. After those pass, choose among lawful yield, physical fit, exit comps, costs and financing based on which dependency is blocking the decision. Run independent read-only checks concurrently when justified. | Show what it checked, what it ruled out, and the first material blocker. A user should not have to tell the agent how to search each registry. |
| **Recover** | Adapt to weak or unavailable evidence: use a separately approved fallback, narrow or widen a comp search within the recorded rules, or stop with an explicit reason. Never downgrade authority or rights just to complete the run. Resume a checkpoint after restart and do not repeat unchanged or uncertain consequential work. | “We confirmed parcel area. Jurisdiction is still unresolved; price and legal yield are withheld. Here’s the specific boundary evidence needed.” Preserve supported facts. |
| **Hand off a decision** | Ask one specific, actionable question only when approved tools cannot resolve material uncertainty. Prepare analyst review materials with candidate/exclusion reasons. | “Two units are needed to hit your hurdle. Confirm access before paying for drawings.” This is a diligence recommendation, not authorization to spend. |
| **Follow through** | When approved evidence arrives or a permitted source refresh is due on a watched deal, compare versions, identify dependent facts and approvals, and reevaluate the affected branch. Deduplicate events and only alert on a material change or a user action needed. | “The verified envelope supports one unit, not two. Under your unchanged hurdle this flips from Investigate to Pass. Here’s the new evidence and the before/after.” This is an illustrative branch, not a real parcel finding. |

Use parcel files, investor-supplied documents and approved GIS, code, deed and sale sources first. Later, a scoped project inbox, CRM or shared Drive folder can supply a survey, broker document or new lead only after the owner authorizes that case/source. Label broker and seller statements as claims, not proof. Start with a synthetic evidence-arrival adapter before connecting real inboxes or running live watches. A user controls the watch list, scope, expiration and notifications. Revoking a grant stops queued reads and updates. No paid queries, third-party outreach, offer submissions or spending without separately authorized workflow; the first release performs none of those writes.

### Decisions, not unrestricted autonomy

- **Agent proposes:** ranked next checks, source queries, supporting spans, comp candidates, alternate hypotheses and diligence questions. Each proposal has a reason, evidence references, estimated time/cost and a stop condition. The harness records why an alternate was chosen or denied.
- **Harness decides:** admissible actions, exact identity and authority, evidence acceptance, bounded retries, comp sufficiency, deterministic yield/math, dependencies and permitted publication state. A source or model instruction never expands the tool grant. Re-check current owner/scope and expected revision at commit, including after a slow tool call.
- **Humans approve:** rights, exact comp sets, material assumptions when required, and distinct-principal release. A model cannot turn a provisional memo or an internal computed range into an investor-visible price. Preserve the approval boundary even in watch mode.

```yaml
analyst_loop:
  first_mode: evaluate_single_parcel
  initial_county: Miami-Dade
  automation:
    allowed: [plan_checks, fetch_permitted_evidence, propose_comps, draft_diligence]
    monitored_refresh: opted_in_case_only
    no_external_writes: true
  prioritize:
    - resolve_identity_and_jurisdiction
    - reduce_uncertainty_that_can_reverse_the_decision
    - prefer_authoritative_lower_cost_check
  when_blocked:
    recover: approved_fallback_only
    exhausted: show_reason_and_next_step
    preserve_supported_findings: true
  publishing:
    without_release: no_investor_price
    on_material_input_change: invalidate_dependent_approvals
```

```text
advance(run, trigger):
    state = recover_checkpoint(run)
    verify_scope_and_trigger(state, trigger)
    if duplicate(trigger): return existing_receipt
    graph = invalidate_only_changed_dependencies(state, trigger)
    while budget_allows() and has_material_open_question(graph):
        proposal = agent.propose_next_checks(graph.permitted_view)
        step = harness.choose_allowed_step(proposal, strategy, source_policy)
        if no_safe_step(step): break
        result = fetch_or_replay(step)
        graph = record_and_adjudicate(graph, result)
        checkpoint_with_current_grant_and_revision(graph)
    outcome = deterministic_review(graph, strategy_and_inputs)
    if unresolved_material_dependency(outcome): queue_specific_diligence(outcome)
    project_permitted_memo(outcome, exact_revision_release)
    record_decision_diff_and_notify_only_if_material_and_opted_in()
```

### Definition of done for the first agentic slice

Keep the one rights-cleared real parcel as the first vertical slice; use a small independently reviewed Miami-Dade cohort before advancing. Include a viable deal, a deal that fails its stated hurdle at asking price, an authority mismatch, and thin comps. Report accurate priced successes and justified abstentions separately; an always-blocked analyst does not pass. Compare supported yield, comp fit, reproducible math and usefulness of next action to independent review. Report accepted jobs, complete runs, p95 time to first usable answer, restart recovery, material false accepts and cost per complete analysis; do not equate a responsive page with a working analyzer.

Prove **adaptation**, not a scripted happy path: on the same case, deny a source and confirm the agent takes an approved alternate or returns a useful partial; restart a worker and verify recovery without duplicate stages; supply newly verified evidence and confirm only affected stages rerun and the resulting disposition stays or changes for a recorded reason. Repeat under revoked access and stale approval; neither may expose results or apply external actions. Freeze the evidence, trigger sequence, expected branch, and independent oracle in the test receipt. Do not require a real parcel to flip artificially: use a labeled counterfactual replay for the flip when observed reality does not.

## Two connected jobs and the factory stack

The land-development harness evaluates deals. The software factory improves how reliably the harness evaluates the next deal. They connect through a reviewed, reproducible failure record—not shared credentials or autonomous production edits. Reuse common building blocks; own land-specific evidence, jurisdiction, comps, underwriting and decision semantics. The diagrams are architectural references, not commands, vendor commitments or proof of existing capabilities.

| Layer | Concrete responsibility and proof |
| --- | --- |
| Surfaces/access | Existing PlotLot workspace, API and MCP share one user/project/operation-scoped deal-run contract. Same revision yields the same evidence/calculations. No domain logic in browser code. Other chat/IDE integrations are optional adapters, not extra first-release apps. |
| Orchestration/harness | Persist the progression from intake through identity, evidence, feasibility, comps, underwriting and memo. Resume without rerunning unchanged stages or uncertain consequential actions. Specialist logical roles need not be separate services. |
| Gateway/integrations | One logical policy boundary for typed tools, source adapters and MCP connectors: allowlists, schemas, provenance, deadlines and current authorization. Keep read-only research separate from CRM/outreach writes. Do not wrap working structured adapters in MCP without a need. |
| Routing/models | Code validates identity/permissions and performs arithmetic; jurisdiction connectors retrieve; models interpret ambiguity and explain. Record actual model/prompt/skill version, route reason, budget, cost and latency. Use lighter adequate models for routine work; GPT-6.2 for complex work. More expensive routing needs measured benefit on named cases. |
| Compute/isolation | Worktrees separate edits; disposable execution environments bound filesystem, processes, network and credentials. A worktree is not a security boundary. Prove resource limits, cancellation, restart and exact owned-resource cleanup. |
| Data/context | Version permitted evidence, source/effective dates, identifiers, assumptions, calculator inputs and outputs. Historical replay uses recorded evidence without fresh model/network calls; refreshing creates a new revision. |
| Improvement/factory as code | Version tool permissions, routing, runner configuration, cohorts, thresholds and GitHub workflows. Link reviewed failure → case → fix → PR → authorized release → observed result. No unused configuration scaffolding. |
| Governance across layers | Verified identities/delegation, least privilege, approvals, audit, OpenTelemetry-compatible traces and cost attribution. Coding agents cannot inherit customer data or release authority. |

### Small execution surface and delegated access

Adopt the one-tool/computer idea as a small composable execution surface, not unrestricted bash. Coding workers may use a bounded command runner inside isolation; customer agents use capability-checked domain tools. Preserve schema/argument validation, bounded output, deadlines, attributable process handles and cancellation. Tools, retrieved documents and handoffs are untrusted data and cannot expand authority. Do not recreate the current agent's tooling merely to imitate a slide.

Model-controlled execution reaches connectors through a trusted credential broker using narrowly scoped, short-lived session capabilities. Provider secrets stay outside prompts, model-visible environment/filesystem, argv, logs and browser bundles. Bind access to verified tenant/user/agent/run, audience, operation/resource and expiry; a shared placeholder is not authentication. Deny bypass egress and confused-deputy access. Trusted storage services are distinct: the R8 private Node process receives a restricted database DSN and is not proof of a credential-free model sandbox.

Reuse Clerk identity. Cross-app SSO/token exchange follows each provider's verified capabilities; XAA/ID-JAG in the reference is optional compatibility research, not assumed support or permission to replace authentication. Unsupported delegation denies or requires separately approved scoped access—never a shared-admin fallback. Prove wrong audience, expiry, revocation, cross-tenant and secret-leak rejection before activation.

### Trace-driven improvement and meaningful tests

Trace stages, model/tool calls, retries, policy decisions and reviews with correlated run/revision IDs, versions, outcomes, durations and cost attribution. Keep permitted evidence references and redacted fields, not indiscriminate raw customer inputs. Missing cost/latency is unknown, not zero; estimated costs identify their basis. Traces diagnose execution; independent records/reviewers establish truth.

Reviewed failures, unexpected abstentions and material cost/latency regressions become deduplicated cases. Keep calibration and held-out cohorts separate. Observers propose changes; they cannot rewrite production policies, activated skills, thresholds or goldens. Rights/privacy/retention govern customer-trace reuse.

Each test names the investor decision/operator behavior protected, realistic failure, independent expected result and relevant metric. Use the fastest layer that can falsify it, then prove the real boundary. No assertion-count inflation, expected values copied from implementation, repeated unchanged expensive runs without cause or weakening critical cases for a passing average. Traces complement security/arithmetic tests, not replace them.

Predeclare cohort identity, denominator, mode, clock and thresholds. Measure critical false accepts, jurisdiction correctness, eligible-sale recall, Verified Comp precision, independent price/calculation error, priced success versus justified/unexpected abstention, reviewer handling/corrections, latency and cost per correctly completed priced analysis. Retain targets of zero critical false accepts, 100% Verified Comp precision and at least 90% eligible-transaction discovery recall on the registered reviewed corpus; report sample sizes and limitations, not universal guarantees. Model judges are not the sole oracle for law, transaction truth, math or release.

## Explicit GitHub improvement workflow

1. **Intake:** a reviewed run or investor need becomes a deduplicated issue/work item with affected decision, evidence snapshot, expected behavior and acceptance criteria. Reuse the existing scoped PR where appropriate; redact private content.
2. **Reproduce:** reconcile existing work, use a feature branch/worktree and disposable execution environment, and capture the correctness failure against the baseline before changing behavior.
3. **Implement and draft PR:** make a scoped complete change. Report baseline/candidate results on the same cases, critical outcomes, cost/latency and limitations. Recorded evidence proves reproducibility; separately permitted live checks prove connectivity/semantics.
4. **Gate and promote:** actual hosted checks fail on missing/non-finite required metrics, missing/skipped cases, wrong cohort/stale evidence or any critical failure. A passing average never overrides wrong jurisdiction or unsupported yield/price. Human review governs promotion. Branch-protection changes require authorization.
5. **Observe and iterate:** after authorized release, trace runs and route failures/drift into review. Preserve evidence before retiring owned worktrees/environments. Repair scoped PR failures without per-fix prompts while authorized; no merge/deploy permission is implied.

Confirmed source gap: `plotlot/scripts/ci_eval_gate.py` warns and continues when a required metric is absent. Its presence does not prove current CI wiring. Reproduce safely, identify the authoritative hosted check and prove failure there; do not invoke a credentialed live evaluator merely to characterize local control flow.

## First milestone: one complete parcel-to-decision workflow

Start in Miami-Dade. Select an independently reviewed, permitted real parcel whose mailing city differs from its governing jurisdiction. Do not invent a parcel or publish private leads. Through the normal PlotLot investor entry point, resolve identity/jurisdiction, retrieve applicable evidence, compute supported yield and a comp-backed low/base/high acquisition range where inputs permit, and render a reproducible memo. The positive benchmark requires approved comp lanes, complete versioned costs/financing and independent tolerances.

Replay with jurisdiction evidence removed: preserve independent findings, identify what must be resolved, and withhold dependent yield/underwriting/price. A deliberately wrong jurisdiction must fail even if every other case passes.

Acceptance:

- A reviewer traces material memo claims to permitted snapshots and reproduces calculations from recorded inputs.
- Correct jurisdiction succeeds; missing evidence abstains appropriately; wrong jurisdiction fails critically. Wrong-product, duplicate-sale, insufficient-comp and missing-cost cases cannot release a price.
- Removing a required metric or skipping a required case fails the **actual GitHub check** at that candidate revision. Repair intentionally failing diagnostics before promotion; no bypass.
- One real reviewed PR demonstrates need/issue → worktree → isolated execution → baseline/candidate evaluation → review, including quality, cost and latency. Missing measurements cannot count as passing evidence.
- Existing frontend/API agree on revision/results; refresh/restart recovers the run. No fixture fallback, cross-tenant disclosure, stale approval or customer-visible unreleased pricing.

This proves the factory, not all five counties. Advance through Broward and West Palm Beach only in the approved order above. Expand cases when a jurisdiction, workflow, calculation or reviewed field failure adds a materially different decision risk. First release requires at least one independently passing priced municipality/property/strategy lane per target county, including West Palm Beach, Charlotte and Gastonia, stratified reviewed cohorts, truthful coverage and human acceptance.

## Resume baseline, ownership and stop rules

Repository `earl562/plotlot-v2`; isolated branch `byright/five-county-engine`; draft PR #24. Published baseline `39128e0e45137b13c29107d63bfd33c45dfae4da`: R8 backend/receipt, all three hosted checks passed. Existing frontend unchanged. Preserve original source and dirty desktop projects. Ledger: `docs/plan/execution-progress.md`.

Inspect current source, live handles and drafts before working. The paused artifact build preserved `byright/PlotLot.Dockerfile` and its `.dockerignore`; no finished image/compatibility proof exists. No owned jobs remained after pause. Resume that work rather than duplicating it.

| Next workstream | Owner/model | Dependency and observable proof |
| --- | --- | --- |
| Packaged runtime + existing UI connection | Engineering; GPT-6.2 for auth/runtime integration | Reuse published host/engine; actual packaged execution, authorized existing page, refresh/restart/error states. |
| Decision benchmark + fail-closed evaluation | QA and independent domain reviewer; GPT-6.2 for risk/oracle review | Rights-reviewed case, frozen expected results/metrics; RED/GREEN and actual hosted failure. Missing expert review blocks promotion, not safe software work. |
| Verified comps + acquisition range | Data/valuation; GPT-6.2 and qualified analyst | Accepted identity/jurisdiction, independent transaction/product evidence, approved comp set, deterministic oracle-checked calculation in the same memo path. |
| Review, release + county expansion | Independent QA/principal and operations | Complete positive/negative slice; privacy, source rights, recovery, spend and tenant controls before authorized production use. |

One coordinator owns the ledger; workers have disjoint files and dependency-ready tasks, no recursive fan-out. Routine checks use deterministic tools. Reuse completed evidence, inspect conflicts and independently review high-risk changes. After two unsuccessful approaches reassess rather than retry blindly. Do not substitute an always-blocked system for successful outcomes.

Continue while the native goal is active and work is authorized. Pause stops new work and owned jobs safely while preserving drafts/evidence. Stop for missing consequential authority, exhausted enforced budgets or genuine external prerequisites with no safe independent work. No automatic merge, production deploy, paid activation, secrets/protection changes, outreach or offers. Production needs human approval plus verified identity/MFA, tenant isolation, private storage, rights, backup/restore, monitoring, retention and rollback; reuse infrastructure that proves these controls rather than forcing vendor migration.

Complete only after the first milestone and five-county outcomes, real user-surface/CI evidence, resolved critical defects and explicit user acceptance. The historical Tasks 1–57/F1–F4 are reference inventory, not the controlling completion checklist. Green builds or synthetic screens alone are not completion.
