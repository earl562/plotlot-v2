"""BCPA MapServer/36 SITUS_CITY, cross-checked against parcels (16) and city limits (3).

Only incorporated cities have a canonical name here. In particular BC is not a
municipality: do not infer a zoning authority from that code.
"""

_CITY_NAMES = {
    "CK": "Coconut Creek",
    "CY": "Cooper City",
    "CS": "Coral Springs",
    "DN": "Dania Beach",
    "DV": "Davie",
    "DB": "Deerfield Beach",
    "FL": "Fort Lauderdale",
    "HA": "Hallandale Beach",
    "HB": "Hillsboro Beach",
    "HW": "Hollywood",
    "LL": "Lauderdale Lakes",
    "LS": "Lauderdale-by-the-Sea",
    "LH": "Lauderhill",
    "LZ": "Lazy Lake",
    "LP": "Lighthouse Point",
    "MG": "Margate",
    "MM": "Miramar",
    "NL": "North Lauderdale",
    "OP": "Oakland Park",
    "PA": "Parkland",
    "PK": "Pembroke Park",
    "PI": "Pembroke Pines",
    "PL": "Plantation",
    "PB": "Pompano Beach",
    "SL": "Sea Ranch Lakes",
    "SW": "Southwest Ranches",
    "SU": "Sunrise",
    "TM": "Tamarac",
    "WP": "West Park",
    "WS": "Weston",
    "WM": "Wilton Manors",
}
BROWARD_CITY_CODES = {name.casefold(): code for code, name in _CITY_NAMES.items()}
BROWARD_CITY_CODES.update({"dania": "DN", "hallandale": "HA", "lauderdale by the sea": "LS"})


def situs_code(value: str) -> str:
    """Resolve a city hint or a recognized raw situs code without broadening a query."""
    key = " ".join(value.split())
    if key.upper() in _CITY_NAMES or key.upper() == "BC":
        return key.upper()
    return BROWARD_CITY_CODES.get(key.casefold(), "")


def municipality(value: str) -> str:
    return _CITY_NAMES.get(situs_code(value), "")
