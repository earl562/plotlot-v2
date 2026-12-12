"""Tests for the eval quality check flow."""

import pytest

from plotlot.pipeline.eval_flow import check_thresholds, load_golden_data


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

    @pytest.mark.parametrize("actual", [None, float("nan"), float("inf"), "1", True])
    def test_invalid_required_metric_fails(self, actual):
        metrics = {"completeness/mean": 0.8}
        if actual is not None:
            metrics["accuracy/mean"] = actual
        assert not check_thresholds(metrics, {"accuracy/mean": 0.5, "completeness/mean": 0.6})

    def test_empty_thresholds(self):
        """No thresholds → always passes."""
        assert check_thresholds({"a": 0.1}, {}) is True


def test_one_wrong_jurisdiction_blocks_an_otherwise_perfect_run(monkeypatch):
    from plotlot.pipeline import eval_flow

    data = load_golden_data()
    case = next(row for row in data if row["inputs"]["address"].startswith("12208 SW"))
    case["outputs"]["municipality"] = "Miami"
    monkeypatch.setattr(eval_flow, "load_golden_data", lambda: data)
    monkeypatch.setattr(
        eval_flow, "run_scorers", lambda _: dict.fromkeys(eval_flow.DEFAULT_THRESHOLDS, 1.0)
    )
    assert not eval_flow.eval_quality_check()


def test_missing_critical_output_and_invented_boundary_result_block_release():
    from plotlot.pipeline.eval_flow import check_cases

    data = load_golden_data()
    assert check_cases(data)
    assert not check_cases([])
    data[0]["outputs"] = None
    assert not check_cases(data)
    data = load_golden_data()
    next(row for row in data if row["expectations"].get("expect_error"))["outputs"] = {
        "max_units": 8
    }
    assert not check_cases(data)
