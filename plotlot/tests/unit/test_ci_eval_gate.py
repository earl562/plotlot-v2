"""Exercise the executable gate with only the evaluator/tracker boundary replaced."""

import runpy
import sys
from pathlib import Path
from unittest.mock import patch

import mlflow.genai
import pytest
from mlflow.models import EvaluationResult


ENTRYPOINT = Path(__file__).resolve().parents[2] / "scripts" / "ci_eval_gate.py"
METRIC = "municipality_match/mean"
AT_THRESHOLDS = {
    "report_completeness/mean": 0.7,
    "numeric_extraction_accuracy/mean": 0.7,
    METRIC: 0.8,
    "confidence_acceptable/mean": 0.7,
}


@pytest.mark.parametrize(
    ("scores", "expected_exit"),
    [
        pytest.param(AT_THRESHOLDS, 0, id="exact-threshold"),
        pytest.param(AT_THRESHOLDS | {METRIC: 1}, 0, id="above-threshold"),
        pytest.param(AT_THRESHOLDS | {METRIC: 0.79999}, 1, id="below-threshold"),
        pytest.param({k: v for k, v in AT_THRESHOLDS.items() if k != METRIC}, 1, id="missing"),
        pytest.param({}, 1, id="empty"),
        pytest.param(AT_THRESHOLDS | {METRIC: None}, 1, id="null"),
        pytest.param(AT_THRESHOLDS | {METRIC: float("nan")}, 1, id="nan"),
        pytest.param(AT_THRESHOLDS | {METRIC: float("inf")}, 1, id="infinity"),
        pytest.param(AT_THRESHOLDS | {METRIC: float("-inf")}, 1, id="negative-infinity"),
        pytest.param(AT_THRESHOLDS | {METRIC: True}, 1, id="boolean"),
        pytest.param(AT_THRESHOLDS | {METRIC: "0.9"}, 1, id="numeric-string"),
    ],
)
def test_cli_gate_exit(scores, expected_exit, monkeypatch):
    result = EvaluationResult(metrics=scores, artifacts={}, run_id="offline-gate")
    monkeypatch.setattr(sys, "argv", [str(ENTRYPOINT), "--tag", "offline-contract"])
    monkeypatch.setattr(sys, "path", sys.path.copy())
    with (
        patch.object(mlflow, "set_tracking_uri"),
        patch.object(mlflow, "set_experiment"),
        patch.object(mlflow.genai, "evaluate", return_value=result) as evaluate,
        pytest.raises(SystemExit) as exit_signal,
    ):
        runpy.run_path(str(ENTRYPOINT), run_name="__main__")

    evaluate.assert_called_once()
    assert exit_signal.value.code == expected_exit
