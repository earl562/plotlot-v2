"""BCPA sales are dated leads, not assertions about the asset at closing."""

from datetime import datetime, timezone
from unittest.mock import patch

import httpx
import pytest

from plotlot.core.types import PropertyRecord
from plotlot.pipeline.comps import find_comparables


async def check(issue=None):
    now = datetime(2026, 6, 15, 12, tzinfo=timezone.utc)
    subject = PropertyRecord(county="Broward", folio="504210140030", lat=26.12, lng=-80.14)

    def row(folio, day):
        return {
            "attributes": {
                "SQLGIS02.DATALAYER.Parcel_Polygons.FOLIO": folio,
                "SQLGIS02.dbo.BCPA_SALES.FOLIO_NUMBER": folio,
                "SQLGIS02.dbo.BCPA_SALES.SALE_AMOUNT": "225000",
                "SQLGIS02.dbo.BCPA_SALES.SALE_DATE": int(day.timestamp() * 1000),
            },
            "geometry": {"x": -80.141, "y": 26.121},
        }

    recent = row("504210140031", now)
    # The earlier year always intersects the requested 13-month window.
    previous = row("504210140032", now.replace(year=now.year - 1, day=1))

    def respond(req):
        path = req.url.path
        if not path.endswith("/query"):
            return httpx.Response(
                200,
                json={
                    "layers": [
                        {"id": 21, "name": f"{now.year} Sales"},
                        {"id": 22, "name": f"{now.year - 1} Sales"},
                    ]
                },
            )
        if path.endswith("/22/query") and issue:
            return httpx.Response(
                200,
                json={"error": {"code": 400}}
                if issue == "error"
                else {"exceededTransferLimit": True, "features": [previous]},
            )
        assert "resultRecordCount" not in req.url.params
        assert req.url.params.get("outFields") != "*"
        rows = (
            [previous] if path.endswith("/22/query") else [recent, recent, row(subject.folio, now)]
        )
        return httpx.Response(200, json={"features": rows})

    real = httpx.AsyncClient
    with (
        patch("plotlot.pipeline.comps.datetime", wraps=datetime) as clock,
        patch(
            "httpx.AsyncClient",
            side_effect=lambda **kw: real(transport=httpx.MockTransport(respond), **kw),
        ),
    ):
        clock.now.return_value = now
        return await find_comparables(subject, months=13)


async def test_broward_queries_official_years_and_keeps_only_unclassified_non_subject_sales():
    result = await check()
    assert {s.parcel_folio for s in result.unclassified_sale_candidates} == {
        "504210140031",
        "504210140032",
    }
    assert len(result.unclassified_sale_candidates) == 2
    assert result.comparables == result.unit_comparables == []
    assert (
        result.adv_per_unit is None and result.estimated_land_value == 0 and result.confidence == 0
    )


@pytest.mark.parametrize("issue", ["truncated", "error"])
async def test_one_bad_broward_year_does_not_masquerade_as_a_complete_search(issue):
    result = await check(issue)
    assert result.unclassified_sale_candidates == []
    assert any("incomplete" in note.lower() for note in result.notes)
