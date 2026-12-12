"""Exercise the two analysis surfaces with the same recorded provider inputs."""

import json
from dataclasses import replace
from unittest.mock import AsyncMock

import pytest

from plotlot.api import routes
from plotlot.core.types import PropertyRecord, SearchResult, ZoningReport
from plotlot.domain.dimensional_standard import DistrictDimensionalStandard, VerificationStatus
from plotlot.pipeline import lookup
from plotlot.pipeline.calculator import calculate_max_units
from plotlot.security.context import reset_tenant, set_tenant

ADDRESS = "12208 SW 220th St, Miami, FL 33170"
AUTHORITY = "Unincorporated Miami-Dade"


@pytest.fixture
def parcel(monkeypatch):
    # Synthetic acre and density isolate the arithmetic from current zoning law.
    record = PropertyRecord(
        address=ADDRESS,
        municipality="UNINCORPORATED COUNTY",
        county="Miami-Dade",
        zoning_code="RU-1",
        lot_size_sqft=43560,
        lat=25.56,
        lng=-80.39,
    )
    standard = DistrictDimensionalStandard(
        municipality=AUTHORITY,
        county="Miami-Dade",
        state="FL",
        district_code="RU-1",
        max_density_units_per_acre=4,
        source_section_id="Test table 1",
        verification_status=VerificationStatus.VERIFIED,
    )

    async def geocode(address):
        return dict(
            municipality="Miami",
            county="Miami-Dade",
            state="FL",
            lat=25.56,
            lng=-80.39,
            formatted_address=address,
        )

    async def analyze(**kwargs):
        return ZoningReport(
            address=ADDRESS,
            formatted_address=ADDRESS,
            municipality=kwargs["municipality"],
            county="Miami-Dade",
            state="FL",
            property_record=kwargs["prop_record"],
            zoning_district="RU-1",
        )

    search = AsyncMock(
        return_value=[
            SearchResult(
                municipality=AUTHORITY,
                section="1",
                section_title="Test",
                chunk_text="RU-1",
                zone_codes=["RU-1"],
                score=1.0,
            )
        ]
    )
    for module in (lookup, routes):
        monkeypatch.setattr(module, "geocode_address", geocode)
        monkeypatch.setattr(module, "lookup_property", AsyncMock(return_value=record))
        monkeypatch.setattr(module, "get_session", AsyncMock(return_value=AsyncMock()))
        monkeypatch.setattr(module, "hybrid_search", search)
        monkeypatch.setattr(module, "_agentic_analysis", analyze)
    monkeypatch.setattr(lookup, "_pipeline_cache", {})
    monkeypatch.setattr(lookup, "get_dimensional_standard", AsyncMock(return_value=standard))
    monkeypatch.setattr(routes, "get_cached_report", AsyncMock(return_value=None))
    monkeypatch.setattr(routes, "cache_report", AsyncMock())
    return record, standard, search


async def test_stream_and_direct_use_same_parcel_authority_without_model_numbers(client, parcel):
    _, _, search = parcel
    report = await lookup.lookup_address(ADDRESS)
    response = await client.post(
        "/api/v1/analyze/stream",
        json={
            "address": ADDRESS,
            "skip_steps": ["comps", "site_risk", "proforma", "coastal_overlay"],
        },
    )
    events = [
        json.loads(line[6:]) for line in response.text.splitlines() if line.startswith("data: ")
    ]
    assert [call.args[1] for call in search.await_args_list] == [AUTHORITY, AUTHORITY]
    result = next(event for event in events if "density_analysis" in event)
    assert result["municipality"] == report.municipality == AUTHORITY
    assert result["density_analysis"]["max_units"] == report.density_analysis.max_units == 4
    assert (
        result["density_analysis"]["origin"] == report.density_analysis.origin == "local_authority"
    )
    assert "Test table 1" in result["sources"]


@pytest.mark.parametrize("status", [VerificationStatus.STAGED, VerificationStatus.UNVERIFIED])
def test_unreviewed_rows_cannot_become_authoritative(parcel, status):
    _, standard, _ = parcel
    result = calculate_max_units(43560, replace(standard, verification_status=status))
    assert result.origin == "unknown"


@pytest.mark.parametrize(
    "change",
    [
        {"county": "Broward"},
        {"state": "NC"},
        {"district_code": "RU-2"},
        {"verification_status": VerificationStatus.STAGED},
        {"source_section_id": ""},
    ],
)
async def test_unrelated_or_unverified_standard_cannot_supply_missing_density(parcel, change):
    _, standard, _ = parcel
    lookup.get_dimensional_standard.return_value = replace(standard, **change)
    report = await lookup.lookup_address(ADDRESS)
    assert report.density_analysis is None


async def test_cache_isolated_from_enrichments_and_other_tenants(parcel):
    _, _, search = parcel
    first = await lookup.lookup_address(ADDRESS)
    first.warnings.append("Private scenario")
    second = await lookup.lookup_address(ADDRESS)
    assert "Private scenario" not in second.warnings
    second.property_record.lot_size_sqft = 42
    assert (await lookup.lookup_address(ADDRESS)).property_record.lot_size_sqft == 43560
    assert search.await_count == 1
    token = set_tenant("another-workspace")
    try:
        await lookup.lookup_address(ADDRESS)
        assert search.await_count == 2
    finally:
        reset_tenant(token)


async def test_missing_jurisdiction_withholds_yield_despite_mailing_city(parcel):
    record, _, _ = parcel
    record.municipality = ""
    report = await lookup.lookup_address(ADDRESS)
    assert report.density_analysis is None
    lookup.get_dimensional_standard.assert_not_awaited()
