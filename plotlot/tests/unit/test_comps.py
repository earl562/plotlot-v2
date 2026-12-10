"""Tests for comparable sales pipeline step."""

from datetime import datetime, timezone

from plotlot.core.types import CompAnalysis, ComparableSale
from plotlot.pipeline.comps import (
    _classify_improved,
    _feature_latlng,
    _haversine_miles,
    _is_arms_length,
    _parse_sale_date,
    _percentile,
    _price_range,
    _score_confidence,
    _within_months,
)


class TestHaversine:
    def test_same_point_zero_distance(self):
        assert _haversine_miles(25.0, -80.0, 25.0, -80.0) == 0.0

    def test_known_distance(self):
        # Miami to Fort Lauderdale ~28 miles
        dist = _haversine_miles(25.7617, -80.1918, 26.1224, -80.1373)
        assert 24 < dist < 32


class TestArmsLength:
    def test_zero_not_arms_length(self):
        assert not _is_arms_length(0)

    def test_hundred_not_arms_length(self):
        assert not _is_arms_length(100)

    def test_normal_price_is_arms_length(self):
        assert _is_arms_length(150_000)


class TestParseSaleDate:
    def test_epoch_ms(self):
        # 2024-01-15 in epoch ms
        result = _parse_sale_date(1705276800000)
        assert result.startswith("2024-01-1")

    def test_string_date(self):
        assert _parse_sale_date("2024-03-15") == "2024-03-15"

    def test_none(self):
        assert _parse_sale_date(None) == ""


class TestPercentile:
    def test_empty(self):
        assert _percentile([], 50) == 0.0

    def test_single(self):
        assert _percentile([42.0], 25) == 42.0

    def test_median_even(self):
        assert _percentile([10.0, 20.0, 30.0, 40.0], 50) == 25.0

    def test_quartiles(self):
        vals = [100.0, 200.0, 300.0, 400.0, 500.0]
        assert _percentile(vals, 25) == 200.0
        assert _percentile(vals, 50) == 300.0
        assert _percentile(vals, 75) == 400.0


class TestPriceRange:
    def test_returns_p25_median_p75(self):
        low, median, high = _price_range([500.0, 100.0, 300.0, 400.0, 200.0])
        assert low == 200.0
        assert median == 300.0
        assert high == 400.0

    def test_ignores_nonpositive(self):
        low, median, high = _price_range([0.0, -5.0, 100.0])
        assert median == 100.0
        assert low == high == 100.0

    def test_empty(self):
        assert _price_range([]) == (0.0, 0.0, 0.0)


class TestWithinMonths:
    def test_recent_sale_passes(self):
        now = datetime(2026, 6, 1, tzinfo=timezone.utc)
        assert _within_months("2026-03-01", 12, now)

    def test_old_sale_excluded(self):
        now = datetime(2026, 6, 1, tzinfo=timezone.utc)
        assert not _within_months("2020-01-01", 12, now)

    def test_only_dated_sales_on_or_before_the_valuation_day_qualify(self):
        now = datetime(2026, 6, 1, 14, tzinfo=timezone.utc)
        for invalid in ("", "not-a-date", "2026-06-02"):
            assert not _within_months(invalid, 12, now)
        assert _within_months("2026-06-01", 12, now)


class TestClassifyImproved:
    def test_vacant_land_no_signals(self):
        improved, units = _classify_improved({}, "UNITS", "BLDG", "YR", "IMP")
        assert improved is False
        assert units == 0

    def test_building_area_does_not_establish_one_unit(self):
        attrs = {"BLDG": "1800"}
        improved, units = _classify_improved(attrs, None, "BLDG", None, None)
        assert improved is True
        assert units == 0

    def test_explicit_unit_count(self):
        attrs = {"UNITS": "6", "BLDG": "8000"}
        improved, units = _classify_improved(attrs, "UNITS", "BLDG", None, None)
        assert improved is True
        assert units == 6

    def test_year_built_marks_improved(self):
        attrs = {"YR": "1998"}
        improved, units = _classify_improved(attrs, None, None, "YR", None)
        assert improved is True


class TestFeatureLatLng:
    def test_point_geometry(self):
        result = _feature_latlng({"x": -80.19, "y": 25.76})
        assert result == (25.76, -80.19)

    def test_polygon_centroid(self):
        rings = [[[-80.0, 25.0], [-80.0, 26.0], [-81.0, 26.0], [-81.0, 25.0]]]
        result = _feature_latlng({"rings": rings})
        assert result is not None
        lat, lng = result
        assert 25.0 <= lat <= 26.0
        assert -81.0 <= lng <= -80.0

    def test_empty_geometry(self):
        assert _feature_latlng({}) is None


class TestScoreConfidence:
    def test_five_recent_comps_high(self):
        assert _score_confidence(5, 0.8) == 0.9

    def test_five_stale_comps_lower(self):
        assert _score_confidence(5, 0.1) == 0.8

    def test_three_comps(self):
        assert _score_confidence(3, 0.0) == 0.75

    def test_no_comps_zero(self):
        assert _score_confidence(0, 0.0) == 0.0


class TestCompAnalysis:
    def test_default_values(self):
        ca = CompAnalysis()
        assert ca.comparables == []
        assert ca.median_price_per_acre == 0.0
        assert ca.confidence == 0.0
        assert ca.unit_comparables == []
        assert ca.adv_source == ""

    def test_with_comparables(self):
        comps = [
            ComparableSale(
                address="123 Main St",
                sale_price=200_000,
                lot_size_sqft=10_000,
                price_per_acre=871_200,
                distance_miles=1.5,
            ),
            ComparableSale(
                address="456 Oak Ave",
                sale_price=250_000,
                lot_size_sqft=12_000,
                price_per_acre=907_500,
                distance_miles=2.0,
            ),
        ]
        ca = CompAnalysis(
            comparables=comps,
            median_price_per_acre=889_350,
            estimated_land_value=220_000,
            confidence=0.5,
        )
        assert len(ca.comparables) == 2
        assert ca.median_price_per_acre == 889_350
        assert ca.confidence == 0.5


# ---------------------------------------------------------------------------
# Discovery keywords (B) + California radius widening (C)
# ---------------------------------------------------------------------------


async def test_replayed_gis_row_does_not_displace_a_distinct_candidate():
    from datetime import datetime, timezone
    from unittest.mock import AsyncMock, patch
    from plotlot.core.types import PropertyRecord
    from plotlot.pipeline.comps import find_comparables

    date = datetime.now(timezone.utc).date().isoformat()
    first = {
        "attributes": {"SALE_DATE": date, "PRICE": 100000},
        "geometry": {"x": -80.1, "y": 26.1},
    }
    second = {
        "attributes": {"SALE_DATE": date, "PRICE": 130000},
        "geometry": {"x": -80.11, "y": 26.1},
    }
    subject = PropertyRecord(county="Broward", lat=26.1, lng=-80.1)
    with (
        patch(
            "plotlot.pipeline.comps_sources.resolve_sales_dataset",
            new=AsyncMock(return_value=("fixture", ["SALE_DATE", "PRICE"])),
        ),
        patch(
            "plotlot.pipeline.comps._query_nearby_sales",
            new=AsyncMock(
                return_value=[
                    {"attributes": {"SALE_DATE": date, "PRICE": 999999}},
                    first,
                    dict(reversed(first.items())),
                    second,
                ]
            ),
        ),
    ):
        result = await find_comparables(subject, max_comps=2)
    assert [sale.sale_price for sale in result.comparables] == [100000, 130000]


async def test_miami_dade_subject_sale_cannot_be_its_own_comp():
    from unittest.mock import AsyncMock, patch
    from plotlot.core.types import PropertyRecord
    from plotlot.pipeline.comps import find_comparables

    subject = PropertyRecord(
        county="Miami-Dade", folio="34-1136-003-3330", lat=25.968, lng=-80.199, lot_size_sqft=7500
    )
    today = datetime.now(timezone.utc).date().isoformat()
    rows = [
        {
            "attributes": {
                "FOLIO": folio,
                "DATEOFSALE_UTC": today,
                "PRICE_1": price,
                "LOT_SIZE": 7500,
                "UNIT_COUNT": units,
            },
            "geometry": {"x": -80.199, "y": 25.968},
        }
        for folio, price, units in [
            ("3411360033330", 900000, 1),
            ("3411360033330", 790000, 0),
            (None, 810000, 0),
            ("3411360033580", 110000, 0),
        ]
    ]
    with patch("plotlot.pipeline.comps._query_nearby_sales", new=AsyncMock(return_value=rows)):
        result = await find_comparables(subject)
    assert [c.sale_price for c in result.comparables] == [110000]
    from dataclasses import asdict
    from plotlot.api.schemas import CompAnalysisResponse

    response = CompAnalysisResponse.model_validate(asdict(result)).model_dump()
    assert response["comparables"][0]["parcel_folio"] == "3411360033580"
    assert result.unit_comparables == []


async def test_miami_current_improvements_do_not_generate_a_finished_home_valuation():
    from unittest.mock import AsyncMock, patch
    from plotlot.core.types import PropertyRecord
    from plotlot.pipeline.comps import find_comparables

    today = datetime.now(timezone.utc).date().isoformat()
    subject = PropertyRecord(
        county="Miami-Dade", folio="3411360033330", lat=25.968, lng=-80.199, lot_size_sqft=7500
    )
    rows = [
        {
            "attributes": {
                "FOLIO": folio,
                "DATEOFSALE_UTC": today,
                "PRICE_1": 400000,
                "LOT_SIZE": 7500,
                "UNIT_COUNT": units,
            },
            "geometry": {"x": -80.199, "y": 25.968},
        }
        for folio, units in [("3411360033580", 1), ("3411360033581", 0)]
    ]
    with patch("plotlot.pipeline.comps._query_nearby_sales", new=AsyncMock(return_value=rows)):
        result = await find_comparables(subject)
    assert len(result.comparables) == len(result.unit_comparables) == 1
    assert result.adv_per_unit is None and result.estimated_land_value == 0
    assert result.confidence == 0 and not result.adv_source


async def test_miami_dade_duplicate_folios_do_not_inflate_comp_evidence():
    from unittest.mock import AsyncMock, patch
    from plotlot.core.types import PropertyRecord
    from plotlot.pipeline.comps import find_comparables

    subject = PropertyRecord(county="Miami-Dade", folio="3411360033330", lat=25.968, lng=-80.199)
    today = datetime.now(timezone.utc).date().isoformat()
    rows = [
        {
            "geometry": {"x": -80.198, "y": 25.968},
            "attributes": {
                "OBJECTID": i,
                "FOLIO": folio,
                "PRICE_1": price,
                "DATEOFSALE_UTC": today,
                "UNIT_COUNT": units,
                "LOT_SIZE": 7500,
            },
        }
        for i, (folio, price, units) in enumerate(
            [
                ("3411360033580", 125000, 0),
                ("34-1136-003-3580", 125000, 0),
                ("3411360033590", 200000, 0),
                ("3411360033590", 800000, 1),
            ]
        )
    ]
    for ordering in (rows, rows[::-1]):
        with patch(
            "plotlot.pipeline.comps._query_nearby_sales", new=AsyncMock(return_value=ordering)
        ):
            result = await find_comparables(subject)
        assert [c.sale_price for c in result.comparables] == [125000]
        assert result.unit_comparables == []


async def test_discarded_recent_sales_do_not_raise_selected_comp_confidence():
    from datetime import timedelta
    from unittest.mock import AsyncMock, patch
    from plotlot.core.types import PropertyRecord
    from plotlot.pipeline.comps import find_comparables

    today = datetime.now(timezone.utc).date()
    rows = [
        {
            "attributes": {
                "SALE_DATE": (today - timedelta(days=age)).isoformat(),
                "PRICE": 120000 + i,
            },
            "geometry": {"x": -80.1 - delta - i * 0.0001, "y": 26.1},
        }
        for age, delta in [(1, 0.02), (250, 0.001)]
        for i in range(5)
    ]
    with (
        patch(
            "plotlot.pipeline.comps_sources.resolve_sales_dataset",
            new=AsyncMock(return_value=("fixture", ["SALE_DATE", "PRICE"])),
        ),
        patch("plotlot.pipeline.comps._query_nearby_sales", new=AsyncMock(return_value=rows)),
    ):
        result = await find_comparables(PropertyRecord(county="Broward", lat=26.1, lng=-80.1))
    assert len(result.comparables) == 5
    assert all(s.sale_date == (today - timedelta(days=250)).isoformat() for s in result.comparables)
    assert result.confidence == 0.8


class TestSanDiegoCompTuning:
    async def test_ca_search_radius_widens_to_5mi(self):
        """A CA subject widens the comp search radius from the 3mi default to 5mi."""
        from unittest.mock import AsyncMock, patch

        from plotlot.core.types import PropertyRecord
        from plotlot.pipeline.comps import find_comparables

        subject = PropertyRecord(county="San Diego", lat=32.76, lng=-117.19, lot_size_sqft=7710.0)
        with (
            patch(
                "plotlot.pipeline.comps_sources.resolve_sales_dataset",
                new=AsyncMock(return_value=None),
            ) as m_resolve,
            patch(
                "plotlot.pipeline.comps._discover_sales_dataset", new=AsyncMock(return_value=None)
            ),
        ):
            await find_comparables(subject, state="CA")

        # resolve_sales_dataset(state, county, lat, lng, radius_miles) — radius widened.
        assert m_resolve.call_args.args[4] == 5.0

    async def test_fl_radius_unchanged(self):
        from unittest.mock import AsyncMock, patch

        from plotlot.core.types import PropertyRecord
        from plotlot.pipeline.comps import find_comparables

        subject = PropertyRecord(county="Broward", lat=26.1, lng=-80.1, lot_size_sqft=7000.0)
        with (
            patch(
                "plotlot.pipeline.comps_sources.resolve_sales_dataset",
                new=AsyncMock(return_value=None),
            ) as m_resolve,
            patch(
                "plotlot.pipeline.comps._discover_sales_dataset", new=AsyncMock(return_value=None)
            ),
        ):
            await find_comparables(subject, state="FL")

        assert m_resolve.call_args.args[4] == 3.0

    async def test_discovery_includes_assessor_and_parcel_keywords(self):
        from unittest.mock import AsyncMock, MagicMock, patch

        from plotlot.pipeline.comps import _discover_sales_dataset

        issued: list[str] = []

        def _capture(url, params=None):
            issued.append((params or {}).get("q", ""))
            resp = MagicMock()
            resp.raise_for_status = MagicMock()
            resp.json = MagicMock(return_value={"data": []})
            return resp

        client = MagicMock()
        client.__aenter__ = AsyncMock(return_value=client)
        client.__aexit__ = AsyncMock(return_value=False)
        client.get = AsyncMock(side_effect=_capture)
        with patch("plotlot.pipeline.comps.httpx.AsyncClient", return_value=client):
            await _discover_sales_dataset("San Diego", "CA")

        assert any("assessor" in q.lower() for q in issued)
        assert any("parcel" in q.lower() for q in issued)
