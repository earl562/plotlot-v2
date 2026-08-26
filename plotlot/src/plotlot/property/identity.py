"""Canonical parcel identity — what makes two requests the same parcel.

**An address is a label, not an identity.** PlotLot has been using one as an
identity anyway: the report cache keys on ``SHA256``-equivalent normalised
address text, so "1233 Hueneme Street", "1233 Hueneme St" and "1233  Hueneme St"
were three parcels as far as the system was concerned. Each got its own pipeline
run, its own cached report, and — because comps, terrain and LLM extraction are
not perfectly deterministic — potentially its own answer. A user who reformatted
their own query could watch the unit count change.

That is survivable while a human types every address into our own UI. It stops
being survivable at an integration boundary, where a customer's system sends
addresses in *their* format, on a schedule, and expects to correlate what comes
back with the record it sent. Without a stable identity their record ids and ours
diverge on the first reformat, permanently and silently.

**The identity is the parcel number.** Counties assign one (APN in California,
folio in Florida), it is stable across spellings, and every provider in
``property/`` already returns it as ``PropertyRecord.folio`` — it simply was
never used as a key. ``parcel_key`` builds the canonical form.

**The address becomes an alias, not the key.** A caller still arrives with text,
so ``normalize_address`` maps their spelling to a lookup alias, and the alias
table records which parcel that spelling resolved to. The first novel spelling of
a parcel still costs a pipeline run — nothing can know two strings are the same
parcel before resolving one of them — but it then lands on the *existing* report
for that parcel rather than forking a second one.

**Why not reuse the two normalisers already in the tree.**
``property/arcgis_utils.normalize_address`` and its byte-identical twin
``retrieval/property._normalize_address`` build ArcGIS ``WHERE`` clauses: they
discard everything after the first comma, because a GIS layer is already scoped
to a county and only wants the street line. Discarding the city is exactly wrong
for an identity — it would merge "100 Main St, Escondido" with "100 Main St,
Oceanside". Same words, different job.
"""

from __future__ import annotations

import re

__all__ = [
    "external_record_key",
    "normalize_address",
    "parcel_key",
    "parcel_key_from_report",
]

#: Street-type suffixes, long form -> the abbreviation everyone else already uses.
#: Only spellings that are unambiguously the same road type; anything whose long
#: form is also a plausible street *name* is left alone.
_SUFFIXES = {
    "street": "st",
    "avenue": "ave",
    "boulevard": "blvd",
    "drive": "dr",
    "road": "rd",
    "lane": "ln",
    "court": "ct",
    "place": "pl",
    "terrace": "ter",
    "circle": "cir",
    "parkway": "pkwy",
    "highway": "hwy",
    "trail": "trl",
    "square": "sq",
    "expressway": "expy",
    "freeway": "fwy",
}

#: Compass directionals. Collapsing these can look lossy ("North Park" -> "n
#: park") but an identity only has to be CONSISTENT, not readable — both
#: spellings of the same neighbourhood must land on one key.
_DIRECTIONALS = {
    "north": "n",
    "south": "s",
    "east": "e",
    "west": "w",
    "northeast": "ne",
    "northwest": "nw",
    "southeast": "se",
    "southwest": "sw",
}

#: Unit designators are normalised but the unit NUMBER is kept. Two units of one
#: building do share a parcel, so merging them would arguably be correct — but
#: only arguably, and a wrong merge silently serves one caller another's report.
#: Normalising the spelling captures the safe half of that.
_UNIT_WORDS = {
    "apartment": "apt",
    "suite": "ste",
    "building": "bldg",
    "number": "unit",
    "#": "unit",
}

_STATES = {
    "california": "ca",
    "florida": "fl",
    "north carolina": "nc",
    "nevada": "nv",
    "arizona": "az",
    "texas": "tx",
}

#: "209th" -> "209". Matches the GIS normalisers deliberately: a parcel resolved
#: through them and an address cached through this one describe the same street.
_ORDINAL = re.compile(r"\b(\d+)(?:st|nd|rd|th)\b")
#: ZIP+4 -> ZIP5. The +4 varies by delivery point, not by parcel.
_ZIP4 = re.compile(r"\b(\d{5})-\d{4}\b")
_PUNCT = re.compile(r"[,.;:'\"()]+")
_WHITESPACE = re.compile(r"\s+")
_KEY_UNSAFE = re.compile(r"[^a-z0-9]+")


def normalize_address(address: str) -> str:
    """Collapse the spellings of one address to a single lookup alias.

    Deterministic and pure. The output is a key, not a display string — it is
    never shown to a user, so readability is not a goal and consistency is.

    Replaces the previous implementation, which lowercased, dropped commas and
    periods, and called ``.replace("  ", " ")`` **once** — so three consecutive
    spaces survived as two and produced a different key than the same address
    typed with one. Suffixes and directionals were not touched at all, making
    "Street" and "St" two parcels.
    """
    text = _STATES_SUB(_ZIP4.sub(r"\1", _PUNCT.sub(" ", address.strip().lower())))
    words = [_WORD_MAP.get(w, w) for w in _WHITESPACE.split(text) if w]
    return _ORDINAL.sub(r"\1", " ".join(words))


def parcel_key(*, state: str, county: str, apn: str) -> str | None:
    """The canonical identity of a parcel, or ``None`` when it has no APN.

    Scoped by state and county because parcel numbers are only unique *within*
    an assessor. San Diego County's ``123-456-78-00`` and a Florida county's
    identically-formatted folio are different parcels, and a bare APN key would
    silently serve one as the other.

    Returns ``None`` rather than a partial key when the APN is missing. A key
    built from state and county alone would collide every parcel in the county
    into one identity — far worse than having no identity at all, which the
    caller already knows how to handle by falling back to the address alias.
    """
    apn_clean = _KEY_UNSAFE.sub("", (apn or "").lower())
    if not apn_clean:
        return None
    state_clean = _KEY_UNSAFE.sub("", (state or "").lower())
    county_clean = _KEY_UNSAFE.sub("", (county or "").lower())
    if not state_clean or not county_clean:
        return None
    return f"{state_clean}:{county_clean}:{apn_clean}"


def parcel_key_from_report(report: dict) -> str | None:
    """Pull the canonical key out of a finished report payload.

    Reads the SSE/cache shape (``asdict(ZoningReport)``), where the parcel number
    lives on the nested property record as ``folio`` — the Florida term, kept
    because that is where the California providers write the APN too.
    """
    if not isinstance(report, dict):
        return None
    record = report.get("property_record")
    if not isinstance(record, dict):
        return None
    return parcel_key(
        state=str(report.get("state") or ""),
        county=str(report.get("county") or ""),
        apn=str(record.get("folio") or ""),
    )


def external_record_key(*, source_system: str, external_id: str) -> str | None:
    """Canonical form of a customer system's own identifier for a parcel.

    The crosswalk's left-hand side. A customer's CRM calls a deal ``OPP-4417``;
    we call the parcel ``ca:sandiego:1461216100``. Neither side should have to
    adopt the other's identifier, and neither side should have to re-derive the
    mapping from an address string that either of them might reformat.

    ``source_system`` is namespaced deliberately: two customers' CRMs both emit
    ``OPP-4417``, and tenant scoping alone is not a reason to let one collide
    with the other inside a single workspace's integrations.
    """
    system = _KEY_UNSAFE.sub("", (source_system or "").lower())
    ident = re.sub(r"\s+", "", (external_id or "").strip().lower())
    if not system or not ident:
        return None
    return f"{system}:{ident}"


# Built once at import: a single word-level lookup covering suffixes,
# directionals and unit designators, so `normalize_address` makes one pass.
_WORD_MAP: dict[str, str] = {**_SUFFIXES, **_DIRECTIONALS, **_UNIT_WORDS}

# State names are two words in one case ("north carolina"), so they are replaced
# on the whole string before it is split into words.
_STATE_PATTERNS = [
    (re.compile(rf"\b{re.escape(long)}\b"), short) for long, short in _STATES.items()
]


def _STATES_SUB(text: str) -> str:  # noqa: N802 - module-private, named for its role
    for pattern, short in _STATE_PATTERNS:
        text = pattern.sub(short, text)
    return text
