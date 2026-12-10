"""Behavioral tests for transport-neutral core decision tools."""

from __future__ import annotations

from unittest.mock import AsyncMock
import json

import pytest

from plotlot.core.types import (
    CompAnalysis,
    DensityAnalysis,
    ExtractionVerification,
    LandProForma,
    PropertyRecord,
    ZoningReport,
)
from plotlot.harness.core_decision_tools import (
    MAX_SCREEN_ADDRESSES,
    handle_analyze_property,
    handle_analyze_upzoning,
    handle_calculate,
    handle_screen_properties,
)
from plotlot.land_use import ToolContext


def _context(*, budget_cents: int = 0) -> ToolContext:
    return ToolContext(
        workspace_id="ws_test",
        actor_user_id="user_test",
        run_id="run_test",
        risk_budget_cents=budget_cents,
        approved_approval_ids=set(),
    )


def _report(
    address: str,
    *,
    max_units: int = 4,
    max_land_price: float = 700_000,
    provisional: bool = False,
) -> ZoningReport:
    return ZoningReport(
        address=address,
        formatted_address=f"{address}, Charlotte, NC",
        municipality="Charlotte",
        county="Mecklenburg",
        state="NC",
        zoning_district="N1-C",
        zoning_description="Neighborhood 1",
        property_record=PropertyRecord(
            address=address,
            municipality="Charlotte",
            county="Mecklenburg",
            owner="Example Owner LLC",
            lot_size_sqft=10_000,
            lot_size_source="assessor",
        ),
        density_analysis=DensityAnalysis(
            max_units=max_units,
            governing_constraint="min_lot_area",
            constraints=[],
            confidence="high",
            origin="local_authority",
        ),
        extraction_verification=ExtractionVerification(
            overall="verified" if not provisional else "partial",
            offer_is_provisional=provisional,
        ),
        comp_analysis=CompAnalysis(
            estimated_land_value=500_000,
            estimated_land_value_low=450_000,
            estimated_land_value_high=550_000,
            adv_per_unit=650_000,
            adv_source="comps",
        ),
        pro_forma=LandProForma(
            gross_development_value=2_600_000,
            max_land_price=max_land_price,
            impact_fees_per_unit=20_000,
            adv_per_unit=650_000,
            max_units=max_units,
            adv_source="comps",
            market="Charlotte",
        ),
        sources=["Charlotte UDO"],
        confidence="high",
    )


@pytest.mark.asyncio
async def test_handle_calculate_returns_clean_whole_number():
    result = await handle_calculate({"expression": "12 * 450000"}, _context())

    assert result == {
        "status": "success",
        "expression": "12 * 450000",
        "result": 5_400_000,
    }


@pytest.mark.asyncio
async def test_handle_calculate_rejects_non_arithmetic_expression():
    expression = "__import__('os').system('id')"

    result = await handle_calculate({"expression": expression}, _context())

    assert result["status"] == "error"
    assert result["expression"] == expression
    assert "arithmetic" in result["message"].lower()


@pytest.mark.asyncio
async def test_handle_analyze_upzoning_prices_only_supplied_scenario_inputs():
    result = await handle_analyze_upzoning(
        {
            "lot_sqft": 20_000,
            "value_per_lot": 300_000,
            "purchase_price": 500_000,
            "entitlement_soft_costs": 50_000,
            "baseline_yield": 2,
            "upzoned_yield": 4,
            "yield_basis": "lots",
        },
        _context(),
    )

    assert result["status"] == "success"
    assert result["all_in_basis"] == 550_000
    assert result["value_source"] == "override"
    assert result["baseline"]["yield_count"] == 2
    assert result["upzoned"]["yield_count"] == 4
    assert result["value_uplift"] == 600_000
    assert result["equity_created"] == 650_000
    assert result["cost_per_yield"] == 137_500


@pytest.mark.asyncio
async def test_handle_analyze_upzoning_requires_positive_lot_area():
    result = await handle_analyze_upzoning({"lot_sqft": 0}, _context())

    assert result == {
        "status": "error",
        "message": "A positive lot_sqft is required for upzoning analysis.",
    }


@pytest.mark.asyncio
async def test_handle_analyze_property_serializes_grounded_decision_fields(monkeypatch):
    report = _report("123 Main St")
    analyze = AsyncMock(return_value=report)
    monkeypatch.setattr("plotlot.pipeline.analyze.analyze_property_deep", analyze)

    result = await handle_analyze_property({"address": "123 Main St"}, _context())

    analyze.assert_awaited_once_with("123 Main St")
    assert result["status"] == "success"
    assert result["address"] == "123 Main St"
    assert result["zoning_code"] == "N1-C"
    assert "owner" not in result
    assert result["lot_size_sqft"] == 10_000
    assert result["lot_size_source"] == "assessor"
    assert result["by_right"]["max_units"] == 4
    assert result["by_right"]["verification"] == "extraction-checked-only"
    assert result["by_right"]["legal_capacity"] == "not-adjudicated"
    assert result["valuation"] == {"status": "withheld", "reason": "no-released-revision"}
    assert "property_record" not in result and "sources" not in result


@pytest.mark.asyncio
async def test_provider_failure_does_not_disclose_private_detail_to_tool_caller(monkeypatch):
    monkeypatch.setattr(
        "plotlot.pipeline.analyze.analyze_property_deep",
        AsyncMock(side_effect=RuntimeError("synthetic-provider-secret")),
    )
    result = await handle_analyze_property({"address": "123 Main St"}, _context())
    assert result["status"] == "error"
    assert "synthetic-provider-secret" not in str(result)


@pytest.mark.asyncio
async def test_handle_analyze_property_requires_address():
    result = await handle_analyze_property({"address": " "}, _context())

    assert result == {"status": "error", "message": "An address is required."}


@pytest.mark.asyncio
async def test_handle_screen_properties_deduplicates_in_input_order_before_capping(monkeypatch):
    addresses = [f"{index} Test St" for index in range(MAX_SCREEN_ADDRESSES + 5)]
    requested = [addresses[0], addresses[0], *addresses[1:]]

    async def fake_analyze(address: str, *, with_comps: bool):
        assert with_comps is False
        index = int(address.split(" ", 1)[0])
        return _report(address, max_land_price=100_000 + index * 10_000)

    analyze = AsyncMock(side_effect=fake_analyze)
    monkeypatch.setattr("plotlot.pipeline.analyze.analyze_property_full", analyze)

    result = await handle_screen_properties(
        {"addresses": requested, "max_results": 2},
        _context(budget_cents=50),
    )

    assert analyze.await_count == MAX_SCREEN_ADDRESSES
    assert result["status"] == "success"
    assert result["screened"] == MAX_SCREEN_ADDRESSES
    assert result["qualified_count"] == MAX_SCREEN_ADDRESSES
    assert [row["address"] for row in result["qualified"]] == addresses[:2]
    assert "score" not in result["qualified"][0] and "max_land_price" not in result["qualified"][0]
    assert result["order"] == "input-order"
    assert result["error_count"] == 0


@pytest.mark.asyncio
async def test_handle_screen_properties_requires_addresses():
    result = await handle_screen_properties({"addresses": []}, _context(budget_cents=50))

    assert result == {
        "status": "error",
        "message": "Provide at least one address to screen.",
    }


@pytest.mark.asyncio
async def test_mcp_masks_nested_reports_and_never_uses_price_or_generic_approval_to_select(
    monkeypatch,
):
    from plotlot.harness.mcp_adapter import MCPAdapter
    from plotlot.harness.runtime import HarnessRuntime
    from plotlot.core.types import ConstraintResult, FloodZoneInfo, SiteRisk

    adapter = MCPAdapter(HarnessRuntime())
    context = _context(budget_cents=50)
    context = context.model_copy(update={"live_network_allowed": True})
    context.approved_approval_ids.add("generic-clean-released")
    secret = "PRIVATE-OWNER-NOTE-19876543"

    def report(address, price, partial=False):
        record = _report(address, max_land_price=price, provisional=partial)
        record.property_record.owner = secret
        record.property_record.assessed_value = price
        record.density_analysis.notes = [secret]
        record.density_analysis.constraints = [ConstraintResult("density", 4, 4, secret)]
        record.site_risk = SiteRisk(flood_zone=FloodZoneInfo("AE", secret, True, "high", secret))
        record.warnings = [secret]
        record.sources = [secret]
        record.development_signals = {"deep": {"note": secret, "max_offer": price}}
        record.formatted_address = secret
        record.claims = [{"private": secret}]
        return record

    a, b = "Parcel A", "Parcel B"
    prices = {a: 19876543, b: 98765432}

    async def one(address):
        return report(address, prices[address])

    async def batch(address, *, with_comps):
        assert not with_comps
        if address == "Missing":
            raise RuntimeError(secret)
        return report(address, prices[address], partial=address == b)

    monkeypatch.setattr("plotlot.pipeline.analyze.analyze_property_deep", one)
    mock_batch = AsyncMock(side_effect=batch)
    monkeypatch.setattr("plotlot.pipeline.analyze.analyze_property_full", mock_batch)

    async def call(tool, args):
        result = await adapter.call_tool(name=tool, arguments=args, context=context)
        assert result.status == "ok"
        serialized = json.dumps(result.result, sort_keys=True)
        assert all(v not in serialized for v in ("19876543", "98765432", secret, "Example Owner"))
        return result.result

    observed = await call("analyze_property", {"address": a, "released": True, "is_clean": True})
    assert observed["flood_zone"] == "AE" and observed["lot_size_sqft"] == 10000
    assert observed["valuation"] == {"status": "withheld", "reason": "no-released-revision"}
    assert set(observed) == {
        "status",
        "address",
        "municipality",
        "county",
        "state",
        "lat",
        "lng",
        "zoning_code",
        "lot_size_sqft",
        "lot_size_source",
        "by_right",
        "flood_zone",
        "flood_risk",
        "valuation",
    }
    assert (await call("screen_properties", {"addresses": [a, b], "min_residual": 0}))[
        "status"
    ] == "error"
    mock_batch.assert_not_awaited()
    args = {"addresses": [a, b, "Missing"], "max_results": 1}
    low = await call("screen_properties", args)
    prices[a], prices[b] = prices[b], prices[a]
    assert (await call("screen_properties", args)) == low
    assert low["qualified_count"] == 2 and [r["address"] for r in low["qualified"]] == [a]
    assert low["error_sample"] == [{"address": "Missing", "error": "property-unavailable"}]
    restricted = await call("screen_properties", {**args, "min_units": 1, "states": ["NC"]})
    assert restricted["qualified_count"] == 1 and restricted["rejected_count"] == 1
    assert restricted["rejected_sample"] == [{"address": b, "reasons": ["min_units-not-matched"]}]
