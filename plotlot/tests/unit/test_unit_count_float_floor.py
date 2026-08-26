"""A dwelling unit must not be lost to floating-point representation.

Density (units/acre) and minimum-lot-area (sqft/DU) are two encodings of ONE
limit. The calculator applies both as separate constraints and takes the lowest,
which is correct when they describe different rules — and silently wrong when
they describe the same one, because in binary floating point the two forms do
not always land on the same side of an integer:

    2.8 u/ac x (108,900 / 43,560)  = 7.0
    108,900 / (43,560 / 2.8)       = 6.999999999999999

`math.floor` returned 7 and 6, `min()` took 6, and the parcel lost a unit with
nothing in the output to show it: the formula string renders "= 7.00" at two
decimal places either way, so the governing constraint reads as arithmetically
correct while being wrong.

`_reconcile_density` performs exactly that round trip at calculator.py:124 when
a source-verified density overrides a contradicting min-lot-area.
"""

from __future__ import annotations

import math

import pytest

from plotlot.core.types import NumericZoningParams
from plotlot.pipeline.calculator import SQFT_PER_ACRE, _floor_units, calculate_max_units

#: Cases found by sweeping plausible densities against plausible lot sizes.
#: Each is an ordinary residential figure, not a contrived edge value.
DIVERGENT_CASES = [
    (2.4, 127_050, 7),
    (2.8, 108_900, 7),
    (3.3, 39_600, 3),
    (4.8, 63_525, 7),
    (5.5, 118_800, 15),
    (5.6, 54_450, 7),
]


class TestFloorUnits:
    @pytest.mark.parametrize(("density", "lot", "expected"), DIVERGENT_CASES)
    def test_both_encodings_of_one_limit_agree(self, density, lot, expected):
        """The regression. Same rule, two spellings, one answer."""
        via_density = density * (lot / SQFT_PER_ACRE)
        via_min_lot = lot / (SQFT_PER_ACRE / density)

        assert _floor_units(via_density) == _floor_units(via_min_lot) == expected

    @pytest.mark.parametrize(("density", "lot", "expected"), DIVERGENT_CASES)
    def test_plain_floor_really_did_disagree(self, density, lot, expected):
        """Proves these cases are real, not a test that would pass regardless.

        If this ever stops failing on plain `math.floor`, the fixture has drifted
        onto values that no longer exercise the bug and the case above is vacuous.
        """
        via_density = density * (lot / SQFT_PER_ACRE)
        via_min_lot = lot / (SQFT_PER_ACRE / density)

        assert math.floor(via_density) != math.floor(via_min_lot)

    @pytest.mark.parametrize(
        ("raw", "expected"),
        [
            (7.0, 7),
            (6.9999, 6),
            (6.99999999, 6),
            (0.9999, 0),
            (6072.9999, 6072),
            (0.0, 0),
        ],
    )
    def test_a_genuine_near_miss_still_floors_down(self, raw, expected):
        """The epsilon must recover exactness, never round in the developer's
        favour. A lot would have to sit within a part in 10^12 of the threshold
        — sub-micron on a residential parcel — to be promoted."""
        assert _floor_units(raw) == expected

    def test_never_negative(self):
        """A negative raw count is nonsense; it must clamp, not propagate."""
        assert _floor_units(-3.5) == 0
        assert _floor_units(-0.0000001) == 0

    def test_holds_across_magnitudes(self):
        """The relative term must keep the epsilon above representation error on
        large counts without swallowing a real fractional remainder."""
        for exponent in range(0, 7):
            magnitude = 10**exponent
            assert _floor_units(float(magnitude)) == magnitude
            assert _floor_units(magnitude - 0.5) == magnitude - 1


class TestThroughTheCalculator:
    """The fix has to hold through the real entry point, not just the helper."""

    @pytest.mark.parametrize(("density", "lot", "expected"), DIVERGENT_CASES)
    def test_a_contradicting_verified_density_does_not_lose_a_unit(self, density, lot, expected):
        """`_reconcile_density` converts a verified density into its reciprocal
        min-lot-area, so BOTH constraints are computed from the round trip. This
        is the path that put the divergence in front of a user."""
        params = NumericZoningParams(
            max_density_units_per_acre=density,
            # Contradicts by >25%, so reconciliation fires and the verified
            # density wins — producing the reciprocal conversion.
            min_lot_area_per_unit_sqft=SQFT_PER_ACRE / density * 3,
        )
        result = calculate_max_units(
            lot, params, density_verified=True, min_lot_area_verified=False
        )
        assert result.max_units == expected

    @pytest.mark.parametrize(("density", "lot", "expected"), DIVERGENT_CASES)
    def test_agreeing_encodings_also_agree_after_flooring(self, density, lot, expected):
        """No contradiction, so both constraints apply independently and `min()`
        takes the lower — the same divergence, reached without reconciliation."""
        params = NumericZoningParams(
            max_density_units_per_acre=density,
            min_lot_area_per_unit_sqft=SQFT_PER_ACRE / density,
        )
        result = calculate_max_units(lot, params)
        assert result.max_units == expected

    def test_the_canonical_parcel_is_unchanged(self):
        """1233 Hueneme: 7,710 sqft at 1,000 sqft/unit = 7 units.

        The regression guard for the fix itself — the epsilon must not perturb
        the parcel every other test in this repo is calibrated against.
        """
        params = NumericZoningParams(min_lot_area_per_unit_sqft=1_000.0)
        assert calculate_max_units(7_710.0, params).max_units == 7

    def test_a_real_fractional_remainder_is_still_discarded(self):
        """7,999 sqft at 1,000 sqft/unit is 7 units, not 8. The ordinance floor
        is a floor; the epsilon must not turn it into a round."""
        params = NumericZoningParams(min_lot_area_per_unit_sqft=1_000.0)
        assert calculate_max_units(7_999.0, params).max_units == 7
