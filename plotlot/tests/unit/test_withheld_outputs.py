"""An abstention must not carry a number.

When no zoning district can be determined there is no verified density or
minimum-lot-area rule to apply, so the unit count — and every dollar figure
computed as ``units x something`` — rests on whatever standard a text search
happened to surface. The pipeline used to publish them anyway: Santee reported
``max_units = 6,073`` under ``zoning_status: not_determined``, with a full cost
stack and a residual land price built on top of it.

Hiding the district while publishing the number built on it is strictly worse
than publishing both, because the reader cannot see what the number rests on.

These tests pin the abstention across BOTH representations — the grounded payload
and the chat re-render — because a field present in only one of them regresses on
the following turn. That trap has already dropped the owner field twice.
"""

from __future__ import annotations

from dataclasses import asdict

import pytest

from plotlot.core.types import (
    CompAnalysis,
    DensityAnalysis,
    DensityUplift,
    ExtractionVerification,
    LandProForma,
    PropertyRecord,
    SensitivityTable,
    ZoningReport,
)
from plotlot.pipeline.trust import (
    WITHHELD_GROUNDING_KEYS,
    WITHHELD_PROFORMA_KEYS,
    ByRightTrust,
    assess_by_right_trust,
)

#: Distinctive values, so a leak is identifiable by sight rather than by a bare
#: None-check. These are the real Santee/Hueneme figures from the bug report.
LEAKABLE = ("6073", "6,073", "4339996", "4,339,996", "519050", "519,050", "9109", "9,109")


def _report(*, zoning_district: str = "RM-3-7", zoning_source: str = "gis") -> ZoningReport:
    """A complete, priced report — the shape that made this bug dangerous."""
    return ZoningReport(
        address="test",
        formatted_address="1233 Hueneme",
        municipality="Santee",
        county="San Diego",
        state="CA",
        zoning_district=zoning_district,
        zoning_source=zoning_source,
        property_record=PropertyRecord(lot_size_sqft=7710.0, lot_size_source="assessor"),
        density_analysis=DensityAnalysis(
            max_units=6073,
            governing_constraint="min_lot_area",
            constraints=[],
            lot_size_sqft=7710.0,
            confidence="high",
        ),
        extraction_verification=ExtractionVerification(
            fields=[], overall="verified", offer_is_provisional=False
        ),
        comp_analysis=CompAnalysis(
            estimated_land_value=880_000.0,
            estimated_land_value_low=800_000.0,
            estimated_land_value_high=960_000.0,
            median_price_per_acre=4_970_000.0,
            adv_per_unit=620_000.0,
            adv_source="comps",
            confidence=0.8,
        ),
        pro_forma=LandProForma(
            gross_development_value=4_339_996.0,
            hard_costs=1_500_000.0,
            soft_costs=300_000.0,
            builder_margin=1_084_999.0,
            impact_fees=163_814.0,
            impact_fees_per_unit=23_402.0,
            max_land_price=519_050.0,
            cost_per_door=280_000.0,
            construction_cost_psf=250.0,
            avg_unit_size_sqft=1_100.0,
            adv_per_unit=620_000.0,
            max_units=6073,
            adv_source="comps",
            market="San Diego",
        ),
        sensitivity=SensitivityTable(
            row_values=[225.0, 250.0],
            col_values=[580_000.0, 620_000.0],
            grid=[[400_000.0, 519_050.0], [380_000.0, 480_000.0]],
        ),
        density_uplift=DensityUplift(base_units=6073, state="CA", max_potential_units=9109),
    )


def _undetermined() -> ZoningReport:
    return _report(zoning_district="", zoning_source="")


def _payload(report: ZoningReport) -> dict:
    from plotlot.pipeline.grounding import _format_grounded_analysis

    return _format_grounded_analysis(report)


# --------------------------------------------------------------------------
# The verdict itself
# --------------------------------------------------------------------------


class TestWithholdingVerdict:
    def test_undetermined_district_withholds(self):
        assert ByRightTrust(zoning_determined=False).dependent_outputs_withheld is True

    def test_determined_district_does_not_withhold(self):
        assert ByRightTrust(zoning_determined=True).dependent_outputs_withheld is False

    @pytest.mark.parametrize(
        "kwargs",
        [
            {"lot_estimated": True},
            {"slope_constrained": True, "slope_measured": True},
            {"extraction_provisional": True},
        ],
    )
    def test_provisional_is_not_withheld(self, kwargs):
        """Withholding is STRICTER than provisional and must not swallow it.

        A soft count is still a count: the reviewer has a question they can
        resolve. Withholding those too would delete most of the product's output
        for no evidential gain.
        """
        trust = ByRightTrust(zoning_determined=True, **kwargs)
        assert trust.is_provisional is True
        assert trust.dependent_outputs_withheld is False

    def test_withheld_always_agrees_with_blocked(self):
        """One verdict, two names. They must never diverge."""
        for determined in (True, False):
            trust = ByRightTrust(zoning_determined=determined)
            assert trust.dependent_outputs_withheld is (trust.review_status == "blocked")


# --------------------------------------------------------------------------
# Representation 1 — the grounded payload
# --------------------------------------------------------------------------


class TestGroundedPayload:
    def test_count_is_withheld_not_zeroed(self):
        """None, never 0. ``max_units: 0`` is a claim that nothing can be built."""
        by_right = _payload(_undetermined())["by_right"]
        assert by_right["max_units"] is None
        assert by_right["max_units_withheld"] is True
        assert by_right["withheld_reason"]

    def test_determined_district_still_reports_the_count(self):
        by_right = _payload(_report())["by_right"]
        assert by_right["max_units"] == 6073
        assert by_right["max_units_withheld"] is False
        assert "withheld_reason" not in by_right

    def test_every_count_derived_figure_is_stripped(self):
        valuation = _payload(_undetermined())["valuation"]
        for key in WITHHELD_GROUNDING_KEYS:
            assert key not in valuation, f"{key} survived the abstention"

    def test_figures_that_do_not_scale_with_the_count_survive(self):
        """The abstention is scoped, not a blackout.

        ADV and impact fees are PER-UNIT market rates, and ``estimated_land_value``
        is acres x $/acre from comps — none of them touch zoning. Blanking them
        would throw away the only land value still honestly reportable here.
        """
        valuation = _payload(_undetermined())["valuation"]
        assert valuation["adv_per_unit"] == 620_000
        assert valuation["impact_fees_per_unit"] == 23_402
        assert valuation["construction_cost_psf"] == 250
        assert valuation["estimated_land_value"] == 880_000
        assert valuation["market"] == "San Diego"

    def test_the_residual_is_gone_specifically(self):
        """The single most dangerous number: it sets a purchase ceiling."""
        valuation = _payload(_undetermined())["valuation"]
        assert "max_land_price_residual" not in valuation
        assert "residual_formula" not in valuation

    def test_sensitivity_grid_is_dropped(self):
        """A grid of dollar figures is the most persuasive form of a refused number."""
        assert _payload(_undetermined()).get("sensitivity") is None
        assert _payload(_report()).get("sensitivity") is not None

    def test_density_bonus_upside_is_dropped(self):
        """``base_units`` IS the withheld count; the bonus only multiplies it."""
        assert _payload(_undetermined()).get("ca_upside") is None
        assert _payload(_report()).get("ca_upside") is not None

    def test_no_withheld_number_appears_anywhere_in_the_payload(self):
        """The catch-all. Any future field carrying these fails here."""
        blob = str(_payload(_undetermined()))
        for leaked in LEAKABLE:
            assert leaked not in blob, f"{leaked} leaked into the payload"

    def test_a_determined_district_still_publishes_everything(self):
        """The abstention must not fire on the happy path."""
        blob = str(_payload(_report()))
        for expected in ("6073", "4339996", "519050"):
            assert expected in blob.replace(",", "")


# --------------------------------------------------------------------------
# Representation 2 — the chat re-render (the dual-representation trap)
# --------------------------------------------------------------------------


class TestChatRerender:
    def _block(self, report: ZoningReport) -> str:
        from plotlot.api.chat import _build_active_analysis_context

        return _build_active_analysis_context(_payload(report))

    def test_renders_a_prohibition_not_an_empty_field(self):
        """A bare ``None`` reads as a formatting glitch, and a blank number beside
        a live cost stack is the gap the narrator has historically filled."""
        block = self._block(_undetermined())
        assert "WITHHELD" in block
        assert "By-right max units: None" not in block
        assert "Do NOT state, estimate, or infer a unit count" in block

    def test_rerender_never_carries_the_withheld_numbers(self):
        block = self._block(_undetermined())
        for leaked in LEAKABLE:
            assert leaked not in block, f"{leaked} leaked into the re-render"

    def test_rerender_forbids_reconstructing_the_figures(self):
        """Per-unit rates still render, so the block must forbid multiplying them."""
        block = self._block(_undetermined())
        assert "PARTIALLY WITHHELD" in block
        assert "Do NOT compute development value" in block

    def test_determined_district_rerender_is_unchanged(self):
        block = self._block(_report())
        assert "By-right max units: 6073" in block
        assert "WITHHELD" not in block


# --------------------------------------------------------------------------
# The deterministic echoes
# --------------------------------------------------------------------------


class TestDeterministicEchoes:
    def test_source_answer_abstains(self):
        """Every line is phrased around a stated count ("Source for the N-unit count")."""
        from plotlot.api.chat import _build_source_answer

        assert _build_source_answer(_payload(_undetermined())) is None

    def test_residual_echo_abstains(self):
        from plotlot.api.chat import _build_residual_answer

        assert _build_residual_answer(_payload(_undetermined()), "what can I pay?") is None

    def test_sensitivity_echo_abstains(self):
        from plotlot.api.chat import _build_sensitivity_answer

        assert _build_sensitivity_answer(_payload(_undetermined())) is None

    def test_upside_echo_abstains_even_when_sb9_is_raised(self):
        """The SB 9 rebuttal asserts the parcel is not single-family zoned.

        That is a positive claim about a district we just said we cannot
        determine, so the echo must abstain rather than rebut.
        """
        from plotlot.api.chat import _build_upside_answer

        assert _build_upside_answer(_payload(_undetermined()), "what about SB 9?") is None

    def test_exit_value_echo_keeps_adv_but_drops_the_project_total(self):
        """ADV is a market rate and survives; GDV is units x ADV and must not."""
        from plotlot.api.chat import _build_comps_answer

        answer = _build_comps_answer(_payload(_undetermined()))
        assert answer is not None
        assert "620,000" in answer
        for leaked in LEAKABLE:
            assert leaked not in answer

    def test_fee_echo_keeps_per_unit_but_drops_the_project_total(self):
        from plotlot.api.chat import _build_fees_answer

        answer = _build_fees_answer(_payload(_undetermined()))
        assert answer is not None
        assert "23,402" in answer
        assert "across" not in answer.lower()

    def test_composite_deal_answer_never_leaks(self):
        """The compound-question path aggregates the echoes above."""
        from plotlot.api.chat import _build_grounded_deal_answer

        answer = _build_grounded_deal_answer(
            _payload(_undetermined()),
            "what's the valuation, the fees, the most I can pay, and my density upside?",
        )
        for leaked in LEAKABLE:
            assert leaked not in (answer or "")


# --------------------------------------------------------------------------
# Cross-transport agreement
# --------------------------------------------------------------------------


class TestCrossTransport:
    """The regression that motivated ``pipeline/trust.py`` in the first place.

    The browser consumes ``asdict(report)`` — a different shape from the grounded
    payload — so the abstention must be applied twice. If only one side applies
    it, the same parcel abstains in chat and reports 6,073 units in the UI.
    """

    def test_withheld_proforma_keys_are_real_fields(self):
        """Guards a silent typo: ``dict.pop(missing)`` and this loop both no-op."""
        pro_forma = asdict(_undetermined())["pro_forma"]
        for key in WITHHELD_PROFORMA_KEYS:
            assert key in pro_forma, f"{key} is not a LandProForma field"

    def test_withheld_grounding_keys_are_real_payload_keys(self):
        """Same guard for the other shape: every key must exist when NOT withheld."""
        valuation = _payload(_report())["valuation"]
        for key in WITHHELD_GROUNDING_KEYS:
            assert key in valuation, f"{key} is never emitted; the strip list is stale"

    def test_both_shapes_reach_the_same_verdict(self):
        report = _undetermined()
        trust = assess_by_right_trust(report)
        assert trust.dependent_outputs_withheld is True
        assert trust.review_status == "blocked"
        assert _payload(report)["by_right"]["max_units"] is None

    def test_sse_route_emits_the_withheld_flag_and_review_status(self):
        """Pinned by string because the route builds the dict inline in a generator."""
        import inspect

        from plotlot.api import routes

        source = inspect.getsource(routes)
        assert '"review_status": _trust.review_status' in source
        assert '"max_units_withheld": _trust.dependent_outputs_withheld' in source
        assert "WITHHELD_PROFORMA_KEYS" in source
