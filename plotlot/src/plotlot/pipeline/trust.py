"""The composite trust gate for a by-right unit count.

A unit count is only as trustworthy as its **inputs**, not just the ordinance rule
it applied. Three inputs can each independently make a count unfirm:

* the **lot area** — an assessor's recorded legal lot, or a GIS polygon estimate
  that once read 6,471 against the assessor's 7,710 and flipped 7 units to 6;
* the **zoning district** — read off a parcel/zoning GIS layer, or absent (in
  which case every dimensional standard behind the count was retrieved without a
  confirmed district);
* the **buildable area** — density is applied to GROSS lot area, which silently
  assumes the whole lot is developable. True in flat Florida, false on a San Diego
  hillside where steep ground is deducted first.

**Why this module exists.** This verdict used to be computed inline in
``api/chat.py``, which meant only the chat and harness transports applied it. The
SSE ``/analyze`` route — what the web UI consumes — derived its own weaker flag
from ``extraction_verification.offer_is_provisional`` alone, so the very same
parcel was PROVISIONAL in chat and firm in the browser. A trust gate that depends
on which door the caller came through is not a trust gate. Compute it here; every
transport reads the same answer.

**Deliberate non-goals.**

* An *unmeasured* slope does not make a count provisional. Terrain is best-effort
  (3DEP can fail, and the SSE path does not measure it at all), and treating
  "unknown" as "constrained" would flag most reports for no evidential reason.
  It is reported honestly as unmeasured rather than quietly as confirmed.
* This module does not *compute* anything it gates; it reads a finished report.

**What it now also decides.** The non-goal above used to read "this module does not
*suppress* a count." It does now, and deliberately: a count with no determined
district was still being published (Santee: ``max_units = 6,073`` under
``zoning_status: not_determined``), together with every dollar figure scaled from
it. Hiding the district while publishing the number built on it is worse than
publishing both — the reader cannot see what the number rests on, so an abstention
reads as a result. ``dependent_outputs_withheld`` names that decision once; each
transport applies it to its own payload shape via ``WITHHELD_GROUNDING_KEYS``.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

from plotlot.core.types import ZoningReport


@dataclass(frozen=True)
class ByRightTrust:
    """Whether a by-right unit count may be presented as firm, and why not.

    **Positive confirmation and known-bad are deliberately different facts**, and
    conflating them is a real bug this type is shaped to prevent. A Florida county
    that simply does not publish lot provenance leaves ``lot_size_source`` empty:
    that is *unknown*, and unknown must not downgrade a count the way a *known*
    polygon estimate does. So each input carries a "confirmed" flag for reporting
    and, where they differ, a separate flag for gating.
    """

    #: Reporting: district was read from a parcel/zoning GIS layer.
    zoning_confirmed: bool = False
    #: Gating: a district exists at all. Absent -> every standard below it is unmoored.
    zoning_determined: bool = False
    #: Reporting: lot area is the county assessor's recorded legal lot.
    lot_confirmed: bool = False
    #: Gating: lot area is known to be a GIS polygon estimate (not merely unknown).
    lot_estimated: bool = False
    #: Slope was actually measured for this parcel (3DEP returned a result).
    slope_measured: bool = False
    #: Gating: measured AND steep enough that gross lot area is no longer a safe proxy.
    slope_constrained: bool = False
    #: Gating: the extraction verifier could not confirm the rule itself.
    extraction_provisional: bool = False
    #: Deterministic, user-facing explanations — echo these, never re-compose them.
    reasons: tuple[str, ...] = field(default_factory=tuple)

    @property
    def buildable_area_confirmed(self) -> bool:
        """True only when slope was measured *and* came back unconstrained.

        Not-measured is reported as not-confirmed. The alternative — defaulting an
        unmeasured parcel to ``True`` — asserts a fact nobody checked, which is the
        exact shape of error this codebase exists to avoid. Note this is a
        *reporting* flag only: an unmeasured slope does not gate ``is_provisional``.
        """
        return self.slope_measured and not self.slope_constrained

    @property
    def is_provisional(self) -> bool:
        return bool(
            self.extraction_provisional
            or self.lot_estimated
            or not self.zoning_determined
            or self.slope_constrained
        )

    @property
    def verification(self) -> str:
        return "provisional" if self.is_provisional else "verified"

    @property
    def review_status(self) -> str:
        """Routing verdict for anything consuming this result downstream.

        The same verdict, expressed as the action it implies rather than the
        confidence it carries — an integration writing back to a customer's deal
        record needs to know whether a human must look at this, and the answer
        must come from the one place that already computes trust.

        Three states, matching the derived-output contract in DESIGN.md §5:

        * ``blocked`` — no zoning district was determined, so every dimensional
          standard behind the count was retrieved without a confirmed district.
          The dependent numeric result is *abstained*, not merely soft; there is
          no question a reviewer could resolve from this report alone.
        * ``needs_review`` — a district exists but an input is unfirm (estimated
          lot, constrained slope, unverified rule). A reviewer can resolve it.
        * ``ready`` — every gating input is confirmed.
        """
        if not self.zoning_determined:
            return "blocked"
        return "needs_review" if self.is_provisional else "ready"

    @property
    def dependent_outputs_withheld(self) -> bool:
        """True when the count — and every figure scaled from it — must NOT be published.

        This is ``review_status == "blocked"`` stated as the action it compels, and
        it is a stricter thing than ``is_provisional``. Provisional means *we
        believe this, softly*. Withheld means *we have no basis to state this at
        all*: without a district there is no min-lot-area and no du/acre, so the
        arithmetic ran on whatever standard a text search happened to surface. The
        output is an abstention, and an abstention must not carry a number.
        """
        return not self.zoning_determined

    @property
    def withheld_reason(self) -> str:
        """The single user-facing sentence explaining an abstention. Echo verbatim."""
        return (
            "No zoning district could be determined for this parcel, so there is no "
            "verified density or minimum-lot-area rule to apply. The unit count and "
            "every figure derived from it (development value, cost stack, residual "
            "land price, sensitivity) are WITHHELD rather than estimated. Figures "
            "that do not depend on the unit count — lot area, ownership, terrain, "
            "site risk, per-unit market rates — are unaffected and remain valid."
        )


def assess_by_right_trust(report: ZoningReport) -> ByRightTrust:
    """Derive the composite trust verdict for ``report``'s by-right count.

    Pure and cheap — call it at render time in each transport rather than caching
    it on the report, because terrain and property data are populated by
    augmentation steps that finish at different points in different pipelines.
    """
    pr = report.property_record
    terrain = report.terrain
    ev = report.extraction_verification
    return _assess(
        zoning_district=report.zoning_district or "",
        zoning_source=report.zoning_source or "",
        lot_source=(pr.lot_size_source if pr else "") or "",
        slope_measured=terrain is not None,
        slope_constrained=bool(terrain and terrain.slope_constrained),
        extraction_provisional=bool(ev and ev.offer_is_provisional),
    )


def assess_by_right_trust_mapping(report: Mapping[str, Any]) -> ByRightTrust:
    """The same verdict, read from a SERIALISED report.

    Some surfaces never hold a ``ZoningReport``: the PDF deal paper is handed
    ``ZoningReportResponse.model_dump()``, and the SSE route works on
    ``asdict(report)``. Without this they each re-derived trust from whatever
    field was nearest to hand — the PDF used bare
    ``extraction_verification.offer_is_provisional``, the exact weak test this
    module was created to replace, so a parcel with no district at all printed
    "MAX OFFER (RESIDUAL)" on a document handed to a seller.

    One rule, two adapters. Adding a third shape means adding an adapter here,
    never re-deriving the verdict at the call site.
    """
    record = report.get("property_record") or {}
    terrain = report.get("terrain")
    verification = report.get("extraction_verification") or {}
    return _assess(
        zoning_district=str(report.get("zoning_district") or ""),
        zoning_source=str(report.get("zoning_source") or ""),
        lot_source=str((record or {}).get("lot_size_source") or ""),
        slope_measured=bool(terrain),
        slope_constrained=bool((terrain or {}).get("slope_constrained")),
        extraction_provisional=bool((verification or {}).get("offer_is_provisional")),
    )


def _assess(
    *,
    zoning_district: str,
    zoning_source: str,
    lot_source: str,
    slope_measured: bool,
    slope_constrained: bool,
    extraction_provisional: bool,
) -> ByRightTrust:
    """The verdict itself, over primitives, so every shape reaches one answer."""
    zoning_confirmed = zoning_source == "gis"
    zoning_determined = bool(zoning_district)
    lot_confirmed = lot_source == "assessor"
    lot_estimated = lot_source == "geometry"

    # Only the GATING conditions produce a reason. An unknown-provenance lot or an
    # unmeasured slope is a gap in what we know, not a defect in the count, and
    # listing it here would tell the user a firm number is shaky.
    reasons: list[str] = []
    if not zoning_determined:
        reasons.append(
            "the zoning district was NOT read from a GIS layer, so every dimensional "
            "standard behind this count is unconfirmed"
        )
    if lot_estimated:
        reasons.append(
            "the lot area is a GIS polygon estimate rather than the assessor's recorded legal lot"
        )
    if slope_constrained:
        reasons.append(
            "density was applied to GROSS lot area on sloped ground, so this is an "
            "UPPER BOUND, not an achievable yield"
        )
    if extraction_provisional:
        reasons.append("automated source-verification of the ordinance rule was inconclusive")

    return ByRightTrust(
        zoning_confirmed=zoning_confirmed,
        zoning_determined=zoning_determined,
        lot_confirmed=lot_confirmed,
        lot_estimated=lot_estimated,
        slope_measured=slope_measured,
        slope_constrained=slope_constrained,
        extraction_provisional=extraction_provisional,
        reasons=tuple(reasons),
    )


#: Grounding-payload keys under ``valuation`` that are a FUNCTION of the unit count.
#:
#: Every one of these is ``units × something`` (or a difference of such terms) in
#: ``pipeline/proforma.py``, so each inherits the count's basis exactly. Listed here
#: rather than inline in a transport because two transports must strip the same set
#: — the dual-representation trap that has already dropped the owner field twice.
#:
#: Deliberately ABSENT, because they do not scale with the count and stay valid:
#: ``adv_per_unit`` / ``adv_per_unit_range`` (a per-unit market rate),
#: ``impact_fees_per_unit`` and its itemised breakdown (a per-unit published fee),
#: ``construction_cost_psf``, ``cost_per_door`` (units cancel), ``market``, and
#: ``estimated_land_value`` / ``land_value_range`` — which are ``acres × $/acre``
#: from comps and never touch zoning. That last one matters: it is the one land
#: value still honestly reportable when the district is unknown.
WITHHELD_GROUNDING_KEYS: frozenset[str] = frozenset(
    {
        "gross_development_value",
        "hard_costs",
        "soft_costs",
        "builder_margin",
        "impact_fees_total",
        "max_land_price_residual",
        "residual_formula",
        "hard_cost_basis",
        "exit_value_formula",
    }
)

#: Equivalent keys on the raw ``ZoningReport`` dataclass dump the SSE route emits.
#: Same policy, different shape: the SSE payload is ``asdict(report)``, so it
#: carries ``pro_forma``/``density_analysis`` sub-dicts rather than ``valuation``.
WITHHELD_PROFORMA_KEYS: frozenset[str] = frozenset(
    {
        "gross_development_value",
        "hard_costs",
        "soft_costs",
        "builder_margin",
        "impact_fees",
        "max_land_price",
    }
)
