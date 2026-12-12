"""Decisions at the seller's ask, using synthetic evidence and explicit cost inputs."""

import pytest

from plotlot.api.chat import _build_active_analysis_context, _format_grounded_analysis
from plotlot.core.types import (
    ComparableSale,
    CompAnalysis,
    DensityAnalysis,
    ExtractionVerification,
    FieldVerification,
    PropertyRecord,
    ZoningReport,
)
from plotlot.harness.core_decision_tools import serialize_analysis_report
from plotlot.pipeline.proforma import calculate_land_pro_forma
from plotlot.pipeline.screening import BuyBox, evaluate_buy_box


@pytest.fixture
def duplex():
    density = DensityAnalysis(
        max_units=2,
        governing_constraint="density",
        constraints=[],
        origin="local_authority",
        confidence="high",
    )
    comps = CompAnalysis(
        adv_per_unit=500_000,
        adv_source="comps",
        unit_comparables=[ComparableSale(sale_price=500_000)],
    )
    return ZoningReport(
        address="Test parcel",
        formatted_address="Test parcel",
        state="FL",
        municipality="Unincorporated Miami-Dade",
        county="Miami-Dade",
        zoning_district="TEST",
        property_record=PropertyRecord(
            folio="TEST-1",
            county="Miami Dade County",
            lot_size_sqft=10_000,
            lot_size_source="assessor",
        ),
        confidence="high",
        density_analysis=density,
        comp_analysis=comps,
        extraction_verification=ExtractionVerification(overall="verified"),
        pro_forma=calculate_land_pro_forma(
            density,
            comps,
            construction_cost_psf=250,
            avg_unit_size_sqft=1000,
            soft_cost_pct=20,
            builder_margin_pct=20,
            impact_fees_per_unit=20_000,
        ),
    )


def test_duplex_residual_is_the_same_across_acquisition_paths(duplex):
    result = evaluate_buy_box(duplex, BuyBox(min_residual=160_000, require_verified=True))
    assert result.status == "qualified"
    assert not result.offer_is_provisional
    assert result.max_land_price == 160_000
    assert evaluate_buy_box(duplex, BuyBox(min_residual=190_000)).status == "rejected"
    for render in (_format_grounded_analysis, serialize_analysis_report):
        assert render(duplex)["valuation"]["max_land_price_residual"] == 160_000


@pytest.mark.parametrize(
    "defect", ["county", "folio", "zoning", "omitted_fees", "stale_units", "missing_exit"]
)
def test_unsupported_price_cannot_reach_buy_box_or_agent(duplex, defect):
    if defect == "county":
        duplex.property_record.county = "Broward"
    elif defect == "folio":
        duplex.property_record.folio = " "
    elif defect == "zoning":
        duplex.extraction_verification.fields.append(
            FieldVerification(field="density", label="Density", status="conflict")
        )
    elif defect == "omitted_fees":
        duplex.pro_forma.max_land_price = 200_000
    elif defect == "stale_units":
        duplex.pro_forma.max_units = 3
    else:
        duplex.pro_forma = calculate_land_pro_forma(duplex.density_analysis)
    screened = evaluate_buy_box(duplex, BuyBox(min_residual=0))
    assert screened.status == "rejected"
    assert screened.max_land_price is None
    assert screened.offer_is_provisional
    for render in (_format_grounded_analysis, serialize_analysis_report):
        val = render(duplex)["valuation"]
        assert val["max_land_price_residual"] is None
        assert val["residual_issue"]
    context = _build_active_analysis_context(_format_grounded_analysis(duplex))
    assert "Max land price (residual)" not in context
    assert "Residual withheld" in context


def test_land_sales_are_not_finished_unit_sales(duplex):
    comps = duplex.comp_analysis
    comps.comparables, comps.unit_comparables = comps.unit_comparables, []
    screened = evaluate_buy_box(duplex, BuyBox())
    assert screened.offer_is_provisional
    assert screened.residual_basis != "comps"
    for render in (_format_grounded_analysis, serialize_analysis_report):
        assert render(duplex)["valuation"]["offer_is_provisional"]


def test_density_source_uses_parcel_authority_and_units_per_acre(duplex):
    from plotlot.api.chat import _build_source_answer

    duplex.extraction_verification.fields = [
        FieldVerification(
            field="far",
            label="FAR",
            source_value=2,
            status="verified",
            citation="Other rule",
            section="Unrelated section",
        ),
        FieldVerification(
            field="max_density_units_per_acre",
            label="Maximum density",
            source_value=10,
            status="verified",
            citation="10 units per acre",
            section="Test table D",
        ),
    ]
    payload = _format_grounded_analysis(duplex)
    answer = _build_source_answer(payload)
    assert "Unincorporated Miami-Dade" in answer
    assert "San Diego" not in answer
    assert "Test table D" in answer and "Unrelated section" not in answer
    assert "10 units/acre" in answer and "sqft/unit" not in answer
    assert "2 units" in answer
    payload["by_right"]["verified_drivers"].pop()
    assert _build_source_answer(payload) is None


def test_unreconciled_driver_cannot_substantiate_a_different_count(duplex):
    from plotlot.api.chat import _build_source_answer

    duplex.extraction_verification.fields = [
        FieldVerification(
            field="max_density_units_per_acre",
            label="Density",
            source_value=4,
            status="verified",
            citation="4 units per acre",
        )
    ]
    # 4 units per acre on 10,000 square feet cannot corroborate a two-unit claim.
    assert _build_source_answer(_format_grounded_analysis(duplex)) is None
