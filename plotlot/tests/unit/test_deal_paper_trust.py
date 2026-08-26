"""The PDF memo is the artifact that leaves the building.

Every other surface — chat, SSE, MCP — is a conversation a reader can interrogate.
The deal paper is a document someone emails to a seller, and it outlives the
session that produced it. It was also the last transport deriving trust on its
own: it read ``extraction_verification.offer_is_provisional`` directly, the exact
weak test ``pipeline/trust.py`` was created to replace.

The consequence was that an estimated lot, a constrained slope, or NO DETERMINED
DISTRICT AT ALL each printed "MAX OFFER (RESIDUAL)" — firm — beside a unit count
and a residual computed from a district we had refused to name.

These tests read what the renderer is actually handed, by spying on the module's
``Paragraph``. Asserting on the PDF bytes is not viable: reportlab compresses the
content streams, so a naive byte probe silently finds nothing and passes.
"""

from __future__ import annotations

from dataclasses import asdict

import pytest

import plotlot.documents.deal_paper as deal_paper
from plotlot.core.types import (
    CompAnalysis,
    DensityAnalysis,
    ExtractionVerification,
    LandProForma,
    PropertyRecord,
    ZoningReport,
)
from plotlot.pipeline.trust import assess_by_right_trust, assess_by_right_trust_mapping
from plotlot.property.terrain import TerrainAnalysis


def _report(
    *,
    zoning_district: str = "RM-3-7",
    lot_source: str = "assessor",
    terrain: TerrainAnalysis | None = None,
) -> ZoningReport:
    return ZoningReport(
        address="x",
        formatted_address="Santee parcel",
        municipality="Santee",
        county="San Diego",
        state="CA",
        zoning_district=zoning_district,
        zoning_source="gis" if zoning_district else "",
        property_record=PropertyRecord(lot_size_sqft=7710.0, lot_size_source=lot_source),
        density_analysis=DensityAnalysis(
            max_units=6073,
            governing_constraint="min_lot_area",
            constraints=[],
            lot_size_sqft=7710.0,
        ),
        comp_analysis=CompAnalysis(
            estimated_land_value=880_000.0,
            adv_per_unit=620_000.0,
            adv_source="comps",
            confidence=0.8,
        ),
        pro_forma=LandProForma(
            gross_development_value=4_339_996.0,
            hard_costs=1_500_000.0,
            max_land_price=519_050.0,
            max_units=6073,
            adv_per_unit=620_000.0,
            adv_source="comps",
            market="San Diego",
        ),
        terrain=terrain,
        # The weak flag says FIRM in every case below. That is the point: the
        # memo must not be able to reach its verdict through this field.
        extraction_verification=ExtractionVerification(
            fields=[], overall="verified", offer_is_provisional=False
        ),
    )


def _steep() -> TerrainAnalysis:
    return TerrainAnalysis(
        mean_slope_pct=43.0,
        max_slope_pct=71.0,
        elevation_min_ft=310.0,
        elevation_max_ft=448.0,
        elevation_differential_ft=138.0,
        steep_fraction=1.0,
        sample_count=64,
        is_steep_hillside=True,
        slope_constrained=True,
    )


def _rendered(report: ZoningReport, monkeypatch) -> str:
    """Every string the memo actually puts on the page."""
    captured: list[str] = []
    real = deal_paper.Paragraph

    def spy(text, *args, **kwargs):
        captured.append(str(text))
        return real(text, *args, **kwargs)

    monkeypatch.setattr(deal_paper, "Paragraph", spy)
    deal_paper.generate_deal_paper_pdf(asdict(report))
    return " | ".join(captured)


class TestWithheldParcel:
    """No district: the count and every figure scaled from it are abstained."""

    def test_the_unit_count_is_not_printed(self, monkeypatch):
        page = _rendered(_report(zoning_district=""), monkeypatch)
        assert "6073" not in page
        assert "6,073" not in page

    def test_the_residual_is_not_printed(self, monkeypatch):
        """A document handed to a seller must not carry a purchase ceiling
        computed from a district we declined to name."""
        page = _rendered(_report(zoning_district=""), monkeypatch)
        assert "519,050" not in page

    def test_the_offer_is_labelled_unavailable_not_merely_provisional(self, monkeypatch):
        """Three states, not two. Provisional means we believe it softly;
        abstained means we have no basis to state it at all."""
        page = _rendered(_report(zoning_district=""), monkeypatch)
        assert "MAX OFFER (NOT AVAILABLE)" in page
        assert "MAX OFFER (RESIDUAL)" not in page

    def test_the_memo_still_renders(self, monkeypatch):
        """Withholding must degrade the document, not break it."""
        assert (
            deal_paper.generate_deal_paper_pdf(asdict(_report(zoning_district="")))[:4] == b"%PDF"
        )


class TestProvisionalParcel:
    """A district exists but an input is unfirm — soft, not abstained."""

    @pytest.mark.parametrize(
        "kwargs",
        [
            {"lot_source": "geometry"},
            {"terrain": _steep()},
        ],
    )
    def test_the_weak_flag_would_have_said_firm(self, kwargs, monkeypatch):
        """Proves these cases exercise the bug rather than passing vacuously."""
        report = _report(**kwargs)
        assert report.extraction_verification is not None
        assert report.extraction_verification.offer_is_provisional is False
        assert assess_by_right_trust(report).is_provisional is True

    @pytest.mark.parametrize(
        "kwargs",
        [
            {"lot_source": "geometry"},
            {"terrain": _steep()},
        ],
    )
    def test_the_memo_marks_the_offer_provisional(self, kwargs, monkeypatch):
        page = _rendered(_report(**kwargs), monkeypatch)
        assert "MAX OFFER (PROVISIONAL)" in page
        assert "MAX OFFER (RESIDUAL)" not in page

    def test_a_soft_count_is_still_printed(self, monkeypatch):
        """Withholding is stricter than provisional and must not swallow it."""
        page = _rendered(_report(lot_source="geometry"), monkeypatch)
        assert "6073" in page
        assert "519,050" in page


class TestConfirmedParcel:
    """The happy path must be untouched."""

    def test_everything_is_printed_and_labelled_firm(self, monkeypatch):
        page = _rendered(_report(), monkeypatch)
        assert "6073" in page
        assert "519,050" in page
        assert "MAX OFFER (RESIDUAL)" in page
        assert "PROVISIONAL" not in page


class TestOneRuleTwoShapes:
    """The mapping adapter exists so no surface re-derives the verdict.

    If the two ever disagree, the split this whole module was built to remove is
    back — just moved into the serialisation boundary.
    """

    @pytest.mark.parametrize(
        "kwargs",
        [
            {},
            {"zoning_district": ""},
            {"lot_source": "geometry"},
            {"lot_source": ""},
            {"terrain": _steep()},
            {"zoning_district": "", "lot_source": "geometry", "terrain": _steep()},
        ],
    )
    def test_dataclass_and_serialised_report_reach_the_same_verdict(self, kwargs):
        report = _report(**kwargs)
        assert assess_by_right_trust(report) == assess_by_right_trust_mapping(asdict(report))

    def test_a_missing_property_record_does_not_raise(self):
        """The memo is handed caller-supplied dicts and cannot assume shape."""
        assert assess_by_right_trust_mapping({}).review_status == "blocked"
        assert assess_by_right_trust_mapping({"property_record": None}).review_status == "blocked"
