"""Tests for the eval quality check flow."""

import pytest

from plotlot.pipeline.eval_flow import check_thresholds


class TestCheckThresholds:
    def test_all_pass(self):
        """All metrics above thresholds → True."""
        metrics = {"accuracy/mean": 0.9, "completeness/mean": 0.8}
        thresholds = {"accuracy/mean": 0.5, "completeness/mean": 0.6}
        assert check_thresholds(metrics, thresholds) is True

    def test_one_fails(self):
        """One metric below threshold → False."""
        metrics = {"accuracy/mean": 0.3, "completeness/mean": 0.8}
        thresholds = {"accuracy/mean": 0.5, "completeness/mean": 0.6}
        assert check_thresholds(metrics, thresholds) is False

    def test_missing_required_metric_fails(self):
        metrics = {"completeness/mean": 0.8}
        thresholds = {"accuracy/mean": 0.5, "completeness/mean": 0.6}
        assert check_thresholds(metrics, thresholds) is False

    def test_empty_override_cannot_disable_default_requirements(self):
        assert check_thresholds({"a": 0.1}, {}) is False

    @pytest.mark.parametrize("floor", [float("nan"), float("inf"), -float("inf"), True, "0.5"])
    def test_invalid_custom_floor_cannot_authorize_a_score(self, floor):
        assert check_thresholds({"accuracy/mean": 1}, {"accuracy/mean": floor}) is False

    def test_impossible_required_fraction_cannot_pass(self):
        assert (
            check_thresholds({"municipality_match/mean": 1.25}, {"municipality_match/mean": 0.8})
            is False
        )

    def test_negative_fraction_floor_cannot_disable_required_minimum(self):
        assert (
            check_thresholds({"municipality_match/mean": 0}, {"municipality_match/mean": -1})
            is False
        )

    def test_integer_outside_mlflow_float_range_cannot_authorize_a_score(self):
        assert check_thresholds({"accuracy/mean": 10**400}, {"accuracy/mean": 0.5}) is False

    @pytest.mark.parametrize(
        ("measured", "meets_minimum"),
        [(9_007_199_254_740_992, False), (9_007_199_254_740_993, True)],
    )
    def test_custom_integer_minimum_keeps_its_exact_boundary(self, measured, meets_minimum):
        thresholds = {"records_checked": 9_007_199_254_740_993}
        assert check_thresholds({"records_checked": measured}, thresholds) is meets_minimum
