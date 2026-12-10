"""BCPA situs codes checked against named City Limits polygons, not city initials."""

from unittest.mock import patch

import pytest

from plotlot.property import lookup_property
from plotlot.retrieval.bulk_search import (
    BROWARD_FIELDS,
    PropertySearchParams,
    _normalize_record,
    build_where_clause,
)
from plotlot.retrieval.property import BROWARD_PROPERTY_URL


@pytest.mark.parametrize(
    ("hint", "code", "name"),
    [
        ("Lighthouse Point", "LP", "Lighthouse Point"),
        ("Lauderhill", "LH", "Lauderhill"),
        ("Lauderdale Lakes", "LL", "Lauderdale Lakes"),
        ("Pompano Beach", "PB", "Pompano Beach"),
        ("Pembroke Pines", "PI", "Pembroke Pines"),
        ("Pembroke Park", "PK", "Pembroke Park"),
        ("Parkland", "PA", "Parkland"),
        ("Weston", "WS", "Weston"),
        ("Wilton Manors", "WM", "Wilton Manors"),
        ("Lauderdale by the Sea", "LS", "Lauderdale-by-the-Sea"),
        ("DN", "DN", "Dania Beach"),
        ("Hallandale", "HA", "Hallandale Beach"),
    ],
)
async def test_search_and_lookup_agree_on_governing_city(hint, code, name):
    where, fm = build_where_clause(PropertySearchParams(county="Broward", city=hint))
    assert where == f"SITUS_CITY='{code}'"
    attrs = dict(
        FOLIO_NUMBER="123456789012",
        SITUS_CITY=code,
        SITUS_STREET_NUMBER="55",
        SITUS_STREET_NAME="EXAMPLE",
        SITUS_STREET_TYPE="ST",
    )
    assert _normalize_record(attrs, None, fm)["city"] == name

    async def county(url, *, where, **kwargs):
        if url == BROWARD_PROPERTY_URL and f"SITUS_CITY='{code}'" in where:
            return [{"attributes": attrs}]
        return []

    with patch("plotlot.retrieval.property._query_arcgis", new=county):
        record = await lookup_property(f"55 Example St, {hint}, FL", "Broward")
    assert record is not None and record.municipality == name


def test_unknown_city_cannot_broaden_bulk_search_or_become_a_jurisdiction():
    query, _ = build_where_clause(PropertySearchParams(county="Broward", city="Not A City"))
    assert query == "1=0"
    assert not _normalize_record({"SITUS_CITY": "XX"}, None, BROWARD_FIELDS)["city"]
