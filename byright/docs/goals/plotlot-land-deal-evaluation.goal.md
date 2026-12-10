# /goal PlotLot land deal evaluation and evidence-driven improvement

Replacement approved December 8, 2026, based on the user's pasted goal and six reference diagrams. The user deleted the old native Goal and explicitly authorized starting this one. This replaces the old 57-task completion contract; completed work remains reusable evidence.

## Objective

Build and continuously improve PlotLot as a land-development acquisition and underwriting harness. Given a parcel and investment strategy, help an investor decide **whether to pursue it, what can plausibly be built, what the investor can pay under stated assumptions, and what must be verified before committing capital.** Support both entry points: evaluating a parcel the investor supplies and screening acquisition candidates against the investor's criteria.

Deliver a reproducible deal memo. Establish parcel identity, governing jurisdiction, source dates, applicable zoning and known site constraints. Distinguish sourced facts, investor inputs, estimates and unknowns. Use versioned, deterministic code for development yield, project costs, financing and residual land value. Show which constraint controls yield, which assumptions drive the offer and which open questions could reverse the decision. Preserve supported findings when one conclusion must be withheld.

Build the software factory around this outcome. Inspect the existing checkout and reuse working infrastructure. For every meaningful change, name the investor decision or operator workflow it improves, define acceptance criteria, reproduce the baseline, make the smallest complete change and compare results on the same cases. Record quality, cost and latency. Require human review for production promotion and external acquisition outreach.

## Build plan: prove the zoning and density answer first

**Product contract:** Given a land parcel, a proposed residential use and an as-of date, ByRight shows which authority governs the land, what zoning and overlays apply, whether the use is by right, and what unit cap follows from the *applicable rule*. It separately states what might physically fit. It never guesses a number to fill a card. A useful zoning answer must work without a price, a chat, or a lead funnel.

**First build:** On the existing PlotLot analysis page, let an authorized investor open **Zoning & Density** for one independently reviewed Miami-Dade parcel. A reviewer must be able to reproduce the answer from the cited sources and calculation. Use the existing Miami Gardens candidate only if it independently qualifies; a postal-city mismatch and county map label are not a verified ordinance result. Nothing in this plan approves that parcel or its zoning.

### What shows above the fold

| Field | What it shows | If the evidence is insufficient |
| --- | --- | --- |
| Parcel and governing authority | Canonical ID, footprint, governing authority for the specific proposal, and as-of date | Preserve independently verified identity/area; explain missing or ambiguous authority. Never infer municipality from the mailing city or centroid. |
| District and overlays | Each applicable map designation and controlling ordinance provision, with source date and effective date separately | Label a map designation as mapped evidence only; identify the unresolved overlay, rule or effective date. |
| Proposed use | By right, prohibited, discretionary, or unverified for **this** proposal | Ask for the specific missing use definition or proof. A discretionary path is not by right. |
| Density rule and legal unit cap | Rule text reference, rate or other governing unit measure, area basis, rounding, binding limit and reproducible calculation | Say which input/rule blocks the number; never show zero for an unknown. A stated rate is not a computed capacity. |
| Preliminary physical yield | Separately evidenced concept yield/range or binding site constraint | State what dimensions, access, parking, setback or other evidence is needed. No inference from the legal cap. |
| Deal economics | Downstream only, after a supported program and required approvals | Leave the price unpublished. No effect on accepted zoning facts. |

**Concrete UX:** “Mapped R-1 • city rule review incomplete. Legal unit cap: not verified. Next check: confirm whether an overlay modifies residential density for this exact parcel.” Above the fold, the user sees the answer and why it stopped; one click opens the source or a rights-permitted extract. Show loading, partial, verified and blocked states in the same UI. Never make an investor read a chat transcript or find this inside a PDF.

### Work packages, not one big rebuild

| Part | Build and reuse | Pass before advancing |
| --- | --- | --- |
| **Z0 · Reproduce the browser baseline** | Existing PlotLot page, authenticated workspace and private runner, existing durable reservation/revision records | Signed browser starts once; after service restart it recovers the same run ID and revision without a second start. A second tenant cannot read result or source. Use existing GIS and restart harnesses. |
| **Z1 · Establish authority** | Exact parcel reconciliation, full polygon, authoritative boundaries and applicability rules; store source version and effective dates | Wrong similarly named parcel fails before downstream calls. Mailing city mismatch can succeed. Split/unresolved jurisdictions stop dependent results, not the verified parcel facts. |
| **Z2 · Deliver verified zoning and density** | One reviewed municipality/product rule pack; versioned district, overlays, allowed use, density math and cited result card | A human reproduces one real Miami-Dade result from authorized evidence. Positive, ambiguous and unfavorable cases all render truthfully. No maximum unit count when a material rule is unknown. |
| **Z3 · Add preliminary site fit** | Available dimensions, setbacks, frontage/access and site constraints; at most two plausible concepts for the pilot | Demonstrate where physical yield is less than the legal cap, and where it cannot be estimated. Don’t imply permit approval or survey-level certainty. |
| **Z4 · Add optional price and scenario economics** | Supported by-right concept, reviewed comp sets and costs; deterministic residual math; retained review/release checks | Bad comps, missing costs or invalid approval withhold price independently of zoning. Show market value, residual budget and approved offer as separate concepts. |
| **Z5 · Prove follow-through and expand** | Agent monitors scoped, approved evidence, reevaluates affected nodes, shows decision diff | Run source interruption, restart and evidence-update tests. Earn Broward, then West Palm Beach, by municipality and lane. Retain Mecklenburg and Gaston in the broader release scope. |

**Scope of first implementation PR:** Z0 baseline reconciliation plus the minimum signed flow needed for the next gate. Do not start a new host, replace the frontend, or reimplement a proven runner. Freeze the authorized Miami-Dade evidence candidate and reviewer expectations in parallel; a missing external rights/authority requirement does not block safe reproduction or replay work. Z0–Z2 together are the first customer milestone. Z4 and the existing five-county release acceptance remain required for a fully priced release, not for accepting an independently verified zoning card.

### Architecture: proposal, proof, projection

```mermaid
flowchart LR
    UI["Existing PlotLot page"] --> API["Signed workspace API"]
    API --> H["OpportunityHarness / revision owner"]
    H --> A["Evidence agent: propose next permitted check"]
    A --> G["Source policy and retrieval gateway"]
    G --> E["Pinned map, ordinance and geometry evidence"]
    E --> R["Accepted authority and versioned rule pack"]
    R --> D["Deterministic use, density and unit cap"]
    D --> C["Zoning & Density card"]
    C --> UI
    E --> F["Preliminary site-fit calculation"]
    D --> F
    F --> U["Approved comp and acquisition economics"]
    U --> V["Distinct-principal price release"]
    H --> L["Append-only run, revisions and redacted receipts"]
```

- **One owner of the run:** reuse the deterministic harness and typed tool registry. The agent picks the next material question and proposes cited evidence. Code decides authority, eligibility, arithmetic and what can be shown. Never put legal/math decisions in the browser or pricing in the zoning result contract.
- **Rule pack, not a prompt:** pin authority, parcel/product coverage, version, reviewer, effective dates, applicability predicates, precedence rules, unit/area basis, rounding and provenance for every operative rule. Adopted, effective, captured and superseded dates are distinct. Do not default to “latest wins,” combine adjacent municipalities, or assume an overlay always replaces or never replaces a base rule. Unsupported applicability is an explicit block, not a fuzzy confidence score.
- **Three linked records:** evidence (publisher, source reference/version, effective/capture dates, rights, digest); accepted claim (subject, authority, rule or observation, exact source span, status, dependencies); result (value, units, claim IDs, operation/input trace, blockers). A permitted source pointer or excerpt must be inspectable; a hash is not an explanation.
- **Revision safety:** partition access by owner/workspace. Check current grant and expected run revision at write and read boundaries. Refresh creates a successor; mark dependent stale results when evidence changes, while preserving history subject to rights and retention. Replay the frozen revision without fresh network/model calls. Dedupe retries using the existing stored reservation. Never clear an old sample by replacing it with a convenient fixture.

### YAML execution contract

Proposed implementation contract, not an activated configuration or actual ordinance.

```yaml
goal: zoning_density_first
first_milestone: Z0_to_Z2
product: small_residential_infill
selected_real_parcel: null
pilot_order:
  - {county: Miami-Dade, municipality: independently_verified}
  - {county: Broward, municipality: independently_verified}
  - {county: Palm Beach, municipality: West Palm Beach}
retained_release_scope: [Mecklenburg, Gaston]
rule_pack:
  require: [governing_authority, applicability, exact_source_span, effective_period,
            supported_use, precedence, area_basis, rounding, reviewed_version]
  unknown_numeric_value: null
  allow_map_label_as_ordinance: false
  allow_model_to_certify_rule: false
surfaces:
  primary: [governing_authority, district, overlays, proposed_use, density_rule, legal_unit_cap]
  separate: [physical_yield, acquisition_price]
  preserve_supported_fields_on_partial: true
modes:
  fixture: {network: deny, legal_coverage_claim: false}
  recorded_real_review: {network: deny, rights_review: required, independent_review: required}
  permitted_refresh: {source_policy: allowlist, creates_successor: true}
release:
  pilot_customer_pricing: false
  county_wide_support: false
  external_outreach: false
  strict_required_case_inventory: true
  critical_false_accept_tolerance: 0
```

### Pseudocode: independently replayable zoning projection

```text
analyze(parcel_request, use, as_of, verified_workspace):
    run = recover_or_reserve_exact_run(parcel_request, use, as_of, verified_workspace)
    subject = require_exact_parcel_and_footprint(run)
    if not subject.accepted: return project(blocked_identity(subject.reason))

    authority = adjudicate_full_parcel_authority(subject, as_of)
    if not authority.accepted:
        return project(subject, block("authority", "legal_cap", authority.reason))

    candidates = gather_permitted_rule_evidence(subject, authority, as_of)
    rules = resolve_effective_rule_pack(candidates, authority, use, as_of)
    if not rules.complete_for_use:
        return project(subject, authority, accepted_map_facts(candidates),
                       block("legal_cap", rules.missing_or_conflicting_inputs))

    use_status = classify_use_by_accepted_rules(use, rules)
    if use_status != BY_RIGHT:
        return project(subject, authority, rules, use_status, legal_cap=null)

    basis = derive_prescribed_area_or_lot_basis(subject, rules)
    if not basis.verified:
        return project(subject, authority, rules, use_status, block("legal_cap", basis.reason))

    legal = apply_reviewed_unit_limits_exactly(rules, basis)
    assert resolvable_evidence_links(legal.inputs, legal.binding_rule)
    record_revision_if_current(run, legal)
    return project(legal, physical_yield=null, acquisition_price=null)
```

Only the rule pack specifies whether the relevant calculation uses gross/net area, lots, overlapping caps or another rule. Use exact units and conversions; don’t introduce floats or round early. A null numerical result carries a reason; a zero is only possible where a verified rule truly produces it. A prohibited/discretionary use is a typed status, not a made-up dwelling count.

### Replay pack and gates

The arithmetic below is **synthetic** and is not a Miami-Dade rule. It tests denominator and rounding independently of the app. The real-parcel oracle must be written by an independent reviewer from authorized, applicable evidence **before** running the product.

```yaml
fixture: synthetic_density_boundary_v1
rule: {rate_units_per_acre: 8, required_area_basis: net, rounding: floor_final}
cases:
  - {id: below_boundary, net_area_acres: "0.249", gross_area_acres: "0.250",
     expected_legal_cap: 1, expected_physical_yield: null, expected_price: null}
  - {id: at_boundary, net_area_acres: "0.250", gross_area_acres: "0.250",
     expected_legal_cap: 2, expected_physical_yield: null, expected_price: null}
  - {id: basis_unverified, net_area_acres: null, gross_area_acres: "0.250",
     expected_legal_cap: null, reason: missing_required_area_basis}
```

| Gate | Independent expectation and evidence |
| --- | --- |
| **Z-G1 · Identity/authority** | Exact subject and governing authority match a rights-reviewed reference. Wrong address variant, geographic edge, split authority or missing authority does not silently resolve. Assert no downstream zoning if authority fails. |
| **Z-G2 · Time, scope, precedence** | Boundary-date change, overlay with different applicability, out-of-scope district and unresolved conflict. Assert the cited controlling rule or explicit blocker, never a cached prior cap. |
| **Z-G3 · Density calculation** | Independent symbolic or hand-calculated expected numbers. Boundary, missing basis, unit conversion and rounding cases. Assert exact cap and which rule bound it. Geometry and comp inputs cannot fabricate a zoning count. |
| **Z-G4 · Surface and evidence** | A reviewed real positive plus blocked comparators through the actual signed page. An independent reviewer opens the source, sees every claim and gets the same result on review. No fixture fallback if an approved source fails. |
| **Z-G5 · Operations** | Restart, duplicate submit, unavailable source and revoked access. Same run resumes; no cross-workspace reads. Record completion, partial/block reasons, p95 time to useful result and cost, separately for fixtures and real runs. |
| **Z-G6 · CI is capable of saying no** | Remove one required case in a safe diagnostic and observe the actual hosted check fail; restore and confirm. A successful aggregate, local tests, or a synthetic fixture cannot excuse a critical false accept or certify a municipality. |

**Track value in a reviewed cohort:** correct authority, correct use, exact legal cap where independently knowable, justified versus unexpected abstention, and time to a usable answer. Count cases and denominators, not green checks. “Always abstain” fails the positive cohort. A compelling memo cannot override a wrong zoning outcome.

**Start-of-work receipt:** commit + current existing-page behavior + selected lane or explicit blocker + immutable reviewed case manifest + two nearest concrete failures + next PR owner. Keep later packages below that priority. **Stop conditions:** no eligible evidence, unresolved material conflict or unsafe access blocks promotion; a software blocker with a safe test path remains active work. Preserve the existing draft, no deployment or outbound action by virtue of this file alone.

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
