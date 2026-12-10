# /goal PlotLot land deal evaluation and evidence-driven improvement

Replacement approved December 8, 2026, based on the user's pasted goal and six reference diagrams. The user deleted the old native Goal and explicitly authorized starting this one. This replaces the old 57-task completion contract; completed work remains reusable evidence.

## Objective

Build and continuously improve PlotLot as a land-development acquisition and underwriting harness. Given a parcel and investment strategy, help an investor decide **whether to pursue it, what can plausibly be built, what the investor can pay under stated assumptions, and what must be verified before committing capital.** Support both entry points: evaluating a parcel the investor supplies and screening acquisition candidates against the investor's criteria.

Deliver a reproducible deal memo. Establish parcel identity, governing jurisdiction, source dates, applicable zoning and known site constraints. Distinguish sourced facts, investor inputs, estimates and unknowns. Use versioned, deterministic code for development yield, project costs, financing and residual land value. Show which constraint controls yield, which assumptions drive the offer and which open questions could reverse the decision. Preserve supported findings when one conclusion must be withheld.

Build the software factory around this outcome. Inspect the existing checkout and reuse working infrastructure. For every meaningful change, name the investor decision or operator workflow it improves, define acceptance criteria, reproduce the baseline, make the smallest complete change and compare results on the same cases. Record quality, cost and latency. Require human review for production promotion and external acquisition outreach.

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

The memo opens with **Pursue / Investigate / Pass**, the main reason, what could reverse that disposition, and the lowest-cost useful next diligence step. Mark recommendation status explicitly: a blocked conclusion is **Investigate**, not a finding that the deal fails. Distinguish ordinance-based capacity, physical fit and financial feasibility. Show market value separately from residual acquisition budget and recommended offer; display a low/base/high range only after its exact evidence and assumptions have been approved for release. If pricing is blocked, say which evidence blocks it and still show valid independent facts.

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
