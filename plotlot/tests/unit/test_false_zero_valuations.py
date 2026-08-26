"""$0 is not a missing value. It is a false one.

A pro forma can return WITHOUT pricing anything: no after-development value per
unit was available, so it stops before GDV and every cost line stays zero. Those
zeros were being published as though they were results:

* ``max land price: $0`` — a claim that the parcel supports no land cost at all,
  on a parcel where no development math was attempted;
* a hard-cost basis line reciting "7 units x 1,000 sqft x $200/sf" for hard costs
  that were never computed and never subtracted from anything;
* ``impact fees/unit: $0`` — an affirmative claim of a free permit.

``grounding.py`` already guarded ``estimated_land_value`` against exactly this
("it renders as '$0' because ``_fmt_money(0.0)`` is truthy"). These tests extend
the same rule to the rest of the pro forma, and pin that the priced path is
untouched.
"""

from __future__ import annotations

import pytest

from plotlot.core.types import (
    CompAnalysis,
    DensityAnalysis,
    ExtractionVerification,
    PropertyRecord,
    ZoningReport,
)
from plotlot.pipeline.cost_model import get_cost_model
from plotlot.pipeline.grounding import _format_grounded_analysis
from plotlot.pipeline.proforma import calculate_land_pro_forma

#: Every figure that is meaningless when the pro forma never priced the project.
UNPRICED_FIELDS = [
    "max_land_price_residual",
    "gross_development_value",
    "hard_costs",
    "soft_costs",
    "builder_margin",
    "impact_fees_total",
    "hard_cost_basis",
    "residual_formula",
    "exit_value_formula",
]


def _payload(*, adv: float | None, cost_model=None) -> dict:
    """A report whose pro forma is priced or not, depending on `adv`."""
    comps = CompAnalysis(
        estimated_land_value=880_000.0,
        median_price_per_acre=4_970_000.0,
        adv_per_unit=adv,
        adv_source="comps" if adv else "",
        confidence=0.7,
    )
    density = DensityAnalysis(
        max_units=7, governing_constraint="min_lot_area", constraints=[], lot_size_sqft=7710.0
    )
    return _format_grounded_analysis(
        ZoningReport(
            address="x",
            formatted_address="1233 Hueneme",
            municipality="San Diego",
            county="San Diego",
            state="CA",
            zoning_district="RM-3-7",
            zoning_source="gis",
            property_record=PropertyRecord(lot_size_sqft=7710.0, lot_size_source="assessor"),
            density_analysis=density,
            comp_analysis=comps,
            pro_forma=calculate_land_pro_forma(density, comps, cost_model=cost_model),
            extraction_verification=ExtractionVerification(
                fields=[], overall="verified", offer_is_provisional=False
            ),
        )
    )


class TestUnpricedProForma:
    @pytest.mark.parametrize("field", UNPRICED_FIELDS)
    def test_no_figure_is_published_as_zero(self, field):
        assert _payload(adv=None)["valuation"].get(field) is None

    def test_the_residual_specifically_is_absent_not_zero(self):
        """The most dangerous of the set: it is read as a purchase ceiling.

        "$0" and "not available" lead to opposite decisions — one says the deal
        supports nothing, the other says we could not tell.
        """
        valuation = _payload(adv=None)["valuation"]
        assert "max_land_price_residual" in valuation
        assert valuation["max_land_price_residual"] is None

    def test_the_cause_is_named(self):
        """ "Not available" alone leaves the reader unable to tell an uncovered
        market from a broken provider."""
        valuation = _payload(adv=None)["valuation"]
        assert "no after-development value per unit" in valuation["residual_basis"].lower()
        assert "never present it as a residual" in valuation["adv_basis"].lower()

    def test_the_land_comp_survives_and_stays_labelled_a_comp(self):
        """It is the one land figure still honestly reportable here — but it is a
        comparable sale, never the most a project can pay."""
        valuation = _payload(adv=None)["valuation"]
        assert valuation["estimated_land_value"] == 880_000
        assert valuation["adv_source"] == "comps_land_value"

    def test_the_residual_echo_abstains(self):
        from plotlot.api.chat import _build_residual_answer

        assert _build_residual_answer(_payload(adv=None), "most I can pay?") is None

    def test_a_zero_impact_fee_is_not_reported_as_free(self):
        """0.0 means no fee schedule resolved, not that the city charges nothing."""
        assert _payload(adv=None)["valuation"].get("impact_fees_per_unit") is None


class TestPricedProFormaIsUnchanged:
    """The guard must not fire on the happy path."""

    def test_every_figure_is_still_published(self):
        valuation = _payload(adv=620_000.0, cost_model=get_cost_model("CA", "San Diego"))[
            "valuation"
        ]
        for field in ("max_land_price_residual", "gross_development_value", "hard_costs"):
            assert valuation.get(field) is not None, field

    def test_the_cost_basis_line_still_renders(self):
        valuation = _payload(adv=620_000.0, cost_model=get_cost_model("CA", "San Diego"))[
            "valuation"
        ]
        assert "BUILDABLE area" in valuation["hard_cost_basis"]

    def test_a_real_impact_fee_still_renders(self):
        valuation = _payload(adv=620_000.0, cost_model=get_cost_model("CA", "San Diego"))[
            "valuation"
        ]
        assert (valuation.get("impact_fees_per_unit") or 0) > 0

    def test_the_residual_echo_still_answers(self):
        from plotlot.api.chat import _build_residual_answer

        payload = _payload(adv=620_000.0, cost_model=get_cost_model("CA", "San Diego"))
        answer = _build_residual_answer(payload, "most I can pay?")
        assert answer is not None
        assert "Max land price" in answer


class TestPartialFeeScheduleWithNoAllInFigure:
    """Regression: the partial-schedule basis sentence formatted the all-in fee
    directly, so making that field nullable crashed the whole payload render."""

    def test_payload_renders_without_an_all_in_figure(self):
        density = DensityAnalysis(
            max_units=7, governing_constraint="min_lot_area", constraints=[], lot_size_sqft=7710.0
        )
        report = ZoningReport(
            address="x",
            formatted_address="1233 Hueneme",
            municipality="San Diego",
            county="San Diego",
            state="CA",
            zoning_district="RM-3-7",
            zoning_source="gis",
            property_record=PropertyRecord(lot_size_sqft=7710.0, lot_size_source="assessor"),
            density_analysis=density,
            # No cost model -> impact_fees_per_unit resolves to 0.0 -> None,
            # while San Diego still has a registered partial DIF schedule.
            pro_forma=calculate_land_pro_forma(density=density, adv_per_unit=900_000.0),
            extraction_verification=ExtractionVerification(
                fields=[], overall="verified", offer_is_provisional=False
            ),
        )
        valuation = _format_grounded_analysis(report)["valuation"]
        assert "$0/unit all-in" not in valuation.get("impact_fees_basis", "")
