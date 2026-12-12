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
    import mlflow

    from plotlot.pipeline import eval_flow

    monkeypatch.setattr(
        mlflow,
        "set_experiment",
        lambda *_: pytest.fail("opened tracking store for an invalid parcel"),
    )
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


@pytest.mark.parametrize("bad", [None, False, float("nan"), 0, 250])
def test_a_single_wrong_or_missing_setback_blocks_an_otherwise_perfect_suite(bad):
    from plotlot.pipeline.eval_flow import check_cases

    data = load_golden_data()
    row = next(r for r in data if "setback_front_ft" in r["expectations"].get("numeric_params", {}))
    params = row["outputs"]["numeric_params"]
    if bad is None:
        del params["setback_front_ft"]
    else:
        params["setback_front_ft"] = bad
    assert not check_cases(data)


def test_missing_setback_metric_fails_the_default_release_thresholds():
    from plotlot.pipeline.eval_flow import DEFAULT_THRESHOLDS

    perfect = dict.fromkeys(DEFAULT_THRESHOLDS, 1.0)
    perfect.pop("setback_accuracy/mean", None)
    assert not check_thresholds(perfect)


def test_mlflow_does_not_inherit_the_parcel_database(monkeypatch):
    from plotlot.config import Settings

    monkeypatch.delenv("MLFLOW_TRACKING_URI", raising=False)
    monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://localhost:5433/plotlot")
    tracking_uri = Settings(_env_file=None).mlflow_tracking_uri
    assert tracking_uri.startswith("sqlite:///")
    monkeypatch.setenv("MLFLOW_TRACKING_URI", "sqlite:///isolated-tracking.db")
    tracking_uri = Settings(_env_file=None).mlflow_tracking_uri
    assert tracking_uri == "sqlite:///isolated-tracking.db"
