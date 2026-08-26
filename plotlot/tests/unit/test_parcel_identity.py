"""An address is a label, not an identity.

The report cache keyed on normalised address text, so "1233 Hueneme Street" and
"1233 Hueneme St" were two parcels: two pipeline runs, two cached reports, and —
because comps, terrain and extraction are not perfectly deterministic — two
answers that can disagree about one piece of ground. A user who reformatted their
own query could watch the unit count change.

At an integration boundary that stops being survivable: a customer's system sends
addresses in their format, on a schedule, and has no way to correlate what comes
back except the string it sent.

These tests pin the collapse rules (pure, exhaustive) and the two things that
must never collapse: different parcels, and a partial key.
"""

from __future__ import annotations

import pytest

from plotlot.property.identity import (
    external_record_key,
    normalize_address,
    parcel_key,
    parcel_key_from_report,
)


class TestAddressCollapse:
    """Spellings of one address must reach one key."""

    @pytest.mark.parametrize(
        "variant",
        [
            "1233 Hueneme Street, San Diego, CA 92101",
            "1233 Hueneme St, San Diego, CA 92101",
            "1233 Hueneme St. San Diego, CA 92101",
            "  1233 Hueneme St, San Diego, Ca 92101  ",
            "1233 Hueneme Street, San Diego, California 92101",
            "1233 Hueneme St, San Diego, CA 92101-4471",
        ],
    )
    def test_variants_reach_one_key(self, variant):
        assert normalize_address(variant) == "1233 hueneme st san diego ca 92101"

    def test_runs_of_whitespace_collapse_completely(self):
        """The original called ``.replace("  ", " ")`` ONCE.

        Three spaces survived as two and produced a different key than the same
        address typed with one — a cache miss caused purely by a stray keystroke.
        """
        assert normalize_address("1233    Hueneme     St") == normalize_address("1233 Hueneme St")

    @pytest.mark.parametrize(
        ("long_form", "short_form"),
        [
            ("100 Oak Avenue", "100 Oak Ave"),
            ("100 Oak Boulevard", "100 Oak Blvd"),
            ("100 Oak Drive", "100 Oak Dr"),
            ("100 Oak Road", "100 Oak Rd"),
            ("100 Oak Lane", "100 Oak Ln"),
            ("100 Oak Court", "100 Oak Ct"),
            ("100 Oak Terrace", "100 Oak Ter"),
            ("100 Oak Parkway", "100 Oak Pkwy"),
            ("100 North Oak St", "100 N Oak St"),
            ("100 Southwest Oak St", "100 SW Oak St"),
            ("100 Oak St Apartment 4", "100 Oak St Apt 4"),
        ],
    )
    def test_suffix_and_directional_spellings_agree(self, long_form, short_form):
        assert normalize_address(long_form) == normalize_address(short_form)

    def test_ordinals_match_the_gis_normalisers(self):
        """A parcel resolved through the ArcGIS matcher and an address cached
        through this one must describe the same street."""
        assert normalize_address("171 NE 209th Ter") == normalize_address("171 NE 209 Ter")

    def test_empty_input_is_empty_not_an_error(self):
        assert normalize_address("") == ""
        assert normalize_address("   ") == ""


class TestAddressesThatMustNotCollapse:
    """The failure mode that would be worse than the bug: serving one caller
    another parcel's report."""

    def test_same_street_different_city(self):
        assert normalize_address("100 Main St, Escondido, CA") != normalize_address(
            "100 Main St, Oceanside, CA"
        )

    def test_different_house_numbers(self):
        assert normalize_address("100 Main St") != normalize_address("102 Main St")

    def test_different_units(self):
        """Two units share a parcel, so merging them is arguably right — but only
        arguably, and a wrong merge silently serves one caller another's report."""
        assert normalize_address("100 Main St Apt 1") != normalize_address("100 Main St Apt 2")

    def test_different_street_types(self):
        assert normalize_address("100 Oak St") != normalize_address("100 Oak Ave")


class TestParcelKey:
    def test_canonical_form(self):
        assert parcel_key(state="CA", county="San Diego", apn="146-121-61-00") == (
            "ca:sandiego:1461216100"
        )

    def test_apn_punctuation_is_irrelevant(self):
        assert parcel_key(state="CA", county="San Diego", apn="146-121-61-00") == parcel_key(
            state="CA", county="San Diego", apn="1461216100"
        )

    def test_county_scopes_the_key(self):
        """Parcel numbers are only unique WITHIN an assessor.

        A bare APN key would serve a San Diego parcel as a Florida one whenever
        the two counties happened to format a number identically.
        """
        assert parcel_key(state="CA", county="San Diego", apn="12345") != parcel_key(
            state="CA", county="Orange", apn="12345"
        )
        assert parcel_key(state="CA", county="Orange", apn="12345") != parcel_key(
            state="FL", county="Orange", apn="12345"
        )

    @pytest.mark.parametrize(
        "kwargs",
        [
            {"state": "CA", "county": "San Diego", "apn": ""},
            {"state": "CA", "county": "San Diego", "apn": "   "},
            {"state": "CA", "county": "San Diego", "apn": "---"},
            {"state": "", "county": "San Diego", "apn": "12345"},
            {"state": "CA", "county": "", "apn": "12345"},
        ],
    )
    def test_incomplete_input_yields_no_key_rather_than_a_partial_one(self, kwargs):
        """A key of state+county alone would collide every parcel in the county
        into one identity — far worse than no identity, which the caller already
        handles by falling back to the address alias."""
        assert parcel_key(**kwargs) is None


class TestParcelKeyFromReport:
    def _report(self, **overrides) -> dict:
        report = {
            "state": "CA",
            "county": "San Diego",
            "property_record": {"folio": "146-121-61-00"},
        }
        report.update(overrides)
        return report

    def test_reads_the_cache_payload_shape(self):
        assert parcel_key_from_report(self._report()) == "ca:sandiego:1461216100"

    def test_missing_parcel_number_yields_no_key(self):
        assert parcel_key_from_report(self._report(property_record={"folio": ""})) is None

    @pytest.mark.parametrize("bad", [None, {}, {"property_record": None}, "not a dict", 42])
    def test_malformed_payloads_do_not_raise(self, bad):
        """This runs on the write path of a completed analysis. Raising here
        would fail a run that had already produced a correct answer."""
        assert parcel_key_from_report(bad) is None


class TestExternalRecordKey:
    def test_namespaced_by_source_system(self):
        """Two customers' CRMs both emit OPP-4417."""
        assert external_record_key(source_system="salesforce", external_id="OPP-4417") != (
            external_record_key(source_system="hubspot", external_id="OPP-4417")
        )

    def test_case_and_whitespace_insensitive(self):
        assert external_record_key(source_system="Salesforce", external_id=" OPP-4417 ") == (
            external_record_key(source_system="salesforce", external_id="opp-4417")
        )

    def test_customer_punctuation_is_preserved(self):
        """It is THEIR namespace. Stripping the hyphen could merge two of their
        records that they deliberately keep distinct."""
        assert external_record_key(source_system="sf", external_id="OPP-4417") == "sf:opp-4417"

    @pytest.mark.parametrize(
        "kwargs",
        [
            {"source_system": "", "external_id": "OPP-1"},
            {"source_system": "sf", "external_id": ""},
            {"source_system": "sf", "external_id": "   "},
        ],
    )
    def test_incomplete_input_yields_no_key(self, kwargs):
        assert external_record_key(**kwargs) is None


class TestOneNormaliserNotThree:
    """The cache and the alias table must agree on what "the same address" means.

    Two notions of it would reintroduce exactly the split this work closes: an
    alias recorded under one spelling rule and looked up under another never
    matches, so the cache silently degrades to per-spelling behaviour again while
    appearing to be fixed.
    """

    def test_cache_reexports_the_identity_normaliser(self):
        from plotlot.api.cache import normalize_address as cache_normalizer

        assert cache_normalizer is normalize_address

    def test_alias_store_uses_the_identity_normaliser(self):
        from plotlot.storage import parcel_identity

        assert parcel_identity.normalize_address is normalize_address

    def test_the_gis_matchers_are_deliberately_different(self):
        """``arcgis_utils`` discards everything after the first comma, because a
        GIS layer is already scoped to a county and only wants the street line.

        That is exactly wrong for an identity — it would merge "100 Main St,
        Escondido" with "100 Main St, Oceanside" — so the two must NOT be unified.
        """
        from plotlot.property.arcgis_utils import normalize_address as gis_normalizer

        assert gis_normalizer is not normalize_address
        assert gis_normalizer("100 Main St, Escondido, CA") == gis_normalizer(
            "100 Main St, Oceanside, CA"
        )
        assert normalize_address("100 Main St, Escondido, CA") != normalize_address(
            "100 Main St, Oceanside, CA"
        )
