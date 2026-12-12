"""Tests for batch buy-box screening (pure eval + async orchestration)."""

import asyncio

from plotlot.core.types import (
    DensityAnalysis,
    ExtractionVerification,
    LandProForma,
    PropertyRecord,
    SiteRisk,
    ZoningReport,
)
from plotlot.pipeline.screening import (
    BuyBox,
    evaluate_buy_box,
    screen_addresses,
    screen_reports,
)


def _report(
    address="1 Main St",
    state="CA",
    county="San Diego",
    zoning="RM-3-9",
    lot_sqft=10_000.0,
    max_units=12,
    residual=900_000.0,
    provisional=False,
    flood="low",
) -> ZoningReport:
    return ZoningReport(
        address=address,
        formatted_address=address,
        municipality="San Diego",
        county=county,
        state=state,
        zoning_district=zoning,
        property_record=PropertyRecord(folio="TEST-1", county=county, lot_size_sqft=lot_sqft),
        density_analysis=DensityAnalysis(
            max_units=max_units, governing_constraint="density", constraints=[]
        ),
        pro_forma=LandProForma(
            max_units=max_units,
            max_land_price=residual,
            adv_per_unit=500_000,
            gross_development_value=500_000 * max_units,
            hard_costs=500_000 * max_units - residual,
            adv_source="override",
        ),
        extraction_verification=ExtractionVerification(offer_is_provisional=provisional),
        site_risk=SiteRisk(overall_risk=flood),
    )


class TestEvaluateBuyBox:
    def test_passes_all_criteria(self):
        bb = BuyBox(
            states=["CA"],
            counties=["San Diego"],
            zoning_prefixes=["RM"],
            min_lot_sqft=5_000,
            max_lot_sqft=20_000,
            min_units=10,
            min_residual=500_000,
        )
        r = evaluate_buy_box(_report(), bb)
        assert r.status == "qualified"
        assert r.reasons == []
        assert r.score == 900_000.0

    def test_wrong_state_rejected(self):
        r = evaluate_buy_box(_report(state="TX"), BuyBox(states=["CA"]))
        assert r.status == "rejected"
        assert any("State" in x for x in r.reasons)

    def test_county_case_insensitive_and_suffix(self):
        r = evaluate_buy_box(_report(county="San Diego County"), BuyBox(counties=["san diego"]))
        assert r.status == "qualified"

    def test_zoning_prefix_mismatch(self):
        r = evaluate_buy_box(_report(zoning="C-2"), BuyBox(zoning_prefixes=["RM", "RD"]))
        assert any("Zoning" in x for x in r.reasons)

    def test_lot_size_bounds(self):
        assert (
            evaluate_buy_box(_report(lot_sqft=3_000), BuyBox(min_lot_sqft=5_000)).status
            == "rejected"
        )
        assert (
            evaluate_buy_box(_report(lot_sqft=99_000), BuyBox(max_lot_sqft=20_000)).status
            == "rejected"
        )

    def test_min_units(self):
        assert evaluate_buy_box(_report(max_units=4), BuyBox(min_units=10)).status == "rejected"

    def test_min_residual(self):
        assert (
            evaluate_buy_box(_report(residual=100_000), BuyBox(min_residual=500_000)).status
            == "rejected"
        )

    def test_high_flood_excluded(self):
        r = evaluate_buy_box(_report(flood="high"), BuyBox(exclude_high_flood_risk=True))
        assert any("flood" in x.lower() for x in r.reasons)

    def test_require_verified_drops_provisional(self):
        r = evaluate_buy_box(_report(provisional=True), BuyBox(require_verified=True))
        assert any("provisional" in x.lower() for x in r.reasons)
        # Same deal qualifies if we don't require verification.
        assert evaluate_buy_box(_report(provisional=True), BuyBox()).status == "qualified"


class TestScreenReports:
    def test_ranks_qualified_by_residual_desc(self):
        reports = [
            _report(address="A", residual=300_000),
            _report(address="B", residual=900_000),
            _report(address="C", residual=600_000),
        ]
        batch = screen_reports(reports, BuyBox())
        assert [r.address for r in batch.qualified] == ["B", "C", "A"]
        assert batch.qualified_count == 3

    def test_max_results_caps(self):
        reports = [_report(address=f"A{i}", residual=i * 1000) for i in range(10)]
        batch = screen_reports(reports, BuyBox(max_results=3))
        assert len(batch.qualified) == 3
        assert batch.qualified[0].address == "A9"  # highest residual first

    def test_splits_qualified_and_rejected(self):
        reports = [_report(address="ok", max_units=12), _report(address="no", max_units=2)]
        batch = screen_reports(reports, BuyBox(min_units=10))
        assert [r.address for r in batch.qualified] == ["ok"]
        assert [r.address for r in batch.rejected] == ["no"]


class TestScreenAddresses:
    async def test_happy_path_ranks_and_callbacks(self):
        data = {
            "A": _report(address="A", residual=300_000),
            "B": _report(address="B", residual=900_000),
        }

        async def analyze(addr):
            return data[addr]

        seen: list[str] = []

        async def on_result(r):
            seen.append(r.address)

        batch = await screen_addresses(
            ["A", "B"], BuyBox(), analyze, concurrency=2, on_result=on_result
        )
        assert [r.address for r in batch.qualified] == ["B", "A"]
        assert sorted(seen) == ["A", "B"]

    async def test_none_and_exception_become_errors(self):
        async def analyze(addr):
            if addr == "none":
                return None
            if addr == "boom":
                raise RuntimeError("kaboom")
            return _report(address=addr)

        batch = await screen_addresses(["ok", "none", "boom"], BuyBox(), analyze)
        assert batch.qualified_count == 1
        assert {r.address for r in batch.errors} == {"none", "boom"}
        assert any("kaboom" in r.error for r in batch.errors)

    async def test_timeout_is_isolated(self):
        async def analyze(addr):
            if addr == "slow":
                await asyncio.sleep(1.0)
            return _report(address=addr)

        batch = await screen_addresses(["fast", "slow"], BuyBox(), analyze, per_item_timeout=0.05)
        errs = {r.address: r.error for r in batch.errors}
        assert errs.get("slow") == "timeout"
        assert batch.qualified_count == 1  # "fast" still processed

    async def test_respects_concurrency_limit(self):
        active = 0
        peak = 0

        async def analyze(addr):
            nonlocal active, peak
            active += 1
            peak = max(peak, active)
            await asyncio.sleep(0.02)
            active -= 1
            return _report(address=addr)

        await screen_addresses([f"a{i}" for i in range(8)], BuyBox(), analyze, concurrency=2)
        assert peak <= 2


def test_unknown_inputs_cannot_satisfy_explicit_buy_box_filters():
    report = _report()
    report.extraction_verification = None
    report.site_risk = None
    report.property_record = None
    report.density_analysis = None
    report.pro_forma = None
    result = evaluate_buy_box(
        report,
        BuyBox(
            require_verified=True,
            exclude_high_flood_risk=True,
            max_lot_sqft=10000,
            min_units=1,
            min_residual=0,
        ),
    )
    assert result.status == "rejected"
    reasons = " ".join(result.reasons).lower()
    assert all(key in reasons for key in ("lot", "flood", "unverified", "residual", "units"))
    assert result.max_units is result.max_land_price is None


def test_unknown_price_is_last_even_when_known_prices_are_negative():
    unknown = _report(address="No exit data")
    unknown.pro_forma = None
    batch = screen_reports([unknown, _report(address="Loss", residual=-100)], BuyBox())
    assert [row.address for row in batch.qualified] == ["Loss", "No exit data"]
    assert batch.qualified[-1].residual_basis == "unavailable"


async def test_stream_screens_actual_flood_evidence_and_keeps_one_error_local(client, monkeypatch):
    import json
    from unittest.mock import AsyncMock
    from plotlot.core.types import FloodZoneInfo

    async def analyze(address, **kwargs):
        report = _report(address=address)
        report.site_risk = None
        report.property_record.lat = 25.5
        report.property_record.lng = -80.4
        if address == "bad":
            raise RuntimeError("provider failed")
        return report

    flood = AsyncMock(
        side_effect=[
            FloodZoneInfo("AE", "", True, "high", ""),
            None,
            FloodZoneInfo("X", "", False, "minimal", ""),
        ]
    )
    monkeypatch.setattr("plotlot.api.screening.analyze_property_full", analyze)
    monkeypatch.setattr("plotlot.pipeline.site_risk._fetch_fema_flood_zone", flood)
    response = await client.post(
        "/api/v1/screen",
        json={
            "addresses": ["high", "unknown", "bad", "low"],
            "exclude_high_flood_risk": True,
            "concurrency": 1,
        },
    )
    rows = [
        json.loads(line[6:]) for line in response.text.splitlines() if line.startswith("data: ")
    ]
    assert flood.await_count == 3
    assert [x["address"] for x in rows[-2]["qualified"]] == ["low"]
    assert [x["address"] for x in rows[-2]["rejected"]] == ["high", "unknown"]
    assert rows[-2]["errors"][0]["address"] == "bad"
    assert len([row for row in rows if "result" in row]) == 4


async def test_sse_disconnect_cancels_outstanding_parcel_work(monkeypatch):
    from plotlot.api.schemas import BuyBoxRequest
    from plotlot.api.screening import screen

    running = asyncio.Event()
    stopped = asyncio.Event()

    async def analyze(address, **kwargs):
        if address == "slow":
            running.set()
            try:
                await asyncio.Event().wait()
            finally:
                stopped.set()
        await running.wait()
        return _report()

    monkeypatch.setattr("plotlot.api.screening.analyze_property_full", analyze)
    response = await screen(BuyBoxRequest(addresses=["slow", "fast"]))
    events = response.body_iterator
    assert "event: start" in await anext(events)
    assert "event: result" in await anext(events)
    await events.aclose()
    assert stopped.is_set()
