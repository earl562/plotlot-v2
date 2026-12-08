"""Evaluation flow — scheduled quality checks against golden dataset.

Runs the golden dataset through all scorers and checks that key metrics
meet minimum thresholds. Designed to run nightly or on-demand.

Usage:
    uv run python -m plotlot.pipeline.eval_flow
"""

import json
import logging
import math
import sys
from collections.abc import Mapping
from pathlib import Path

logger = logging.getLogger(__name__)


GOLDEN_DATA_PATH = (
    Path(__file__).resolve().parent.parent.parent.parent / "tests" / "eval" / "golden_data.json"
)

# Minimum acceptable metric values — below these, the eval fails
DEFAULT_THRESHOLDS = {
    "report_completeness/mean": 0.7,
    "numeric_extraction_accuracy/mean": 0.7,
    "municipality_match/mean": 0.8,
    "confidence_acceptable/mean": 0.7,
}


def load_golden_data(path: Path | None = None) -> list[dict]:
    """Load golden dataset from JSON file."""
    p = path or GOLDEN_DATA_PATH
    data: list[dict] = json.loads(p.read_text())
    logger.info("Loaded %d golden samples from %s", len(data), p)
    return data


def run_scorers(golden_data: list[dict]) -> dict:
    """Run all scorers via MLflow evaluate and return metrics."""
    import mlflow
    import mlflow.genai

    from plotlot.config import settings

    mlflow.set_tracking_uri(settings.mlflow_tracking_uri)
    mlflow.set_experiment(settings.mlflow_experiment_name)

    # Import scorers from test module
    sys.path.insert(0, str(GOLDEN_DATA_PATH.parent.parent.parent))
    from tests.eval.scorers import ALL_SCORERS

    result = mlflow.genai.evaluate(data=golden_data, scorers=ALL_SCORERS)
    metrics = result.metrics or {}
    logger.info("Eval metrics: %s", metrics)
    return metrics


def _metric_number(value: object, *, fraction: bool) -> int | float:
    """Read an MLflow number without accepting strings, booleans or invalid fractions."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError("not numeric")
    try:
        finite = math.isfinite(value)
    except OverflowError:
        raise ValueError("outside the finite MLflow numeric range") from None
    if not finite:
        raise ValueError("not finite")
    if fraction and not 0 <= value <= 1:
        raise ValueError("outside [0, 1]")
    # Use the original number for the gate; conversion can round an integer minimum down.
    return value


def check_thresholds(
    metrics: Mapping[str, object],
    thresholds: dict[str, float] | None = None,
) -> bool:
    """Require every configured MLflow aggregate to be finite and meet its minimum."""
    thresholds = thresholds or DEFAULT_THRESHOLDS
    passed = True

    for metric_name, floor in thresholds.items():
        fraction = metric_name in DEFAULT_THRESHOLDS
        try:
            min_value = _metric_number(floor, fraction=fraction)
        except ValueError as exc:
            logger.error("THRESHOLD FAILED: %s invalid minimum: %s", metric_name, exc)
            passed = False
            continue
        if metric_name not in metrics:
            logger.error("THRESHOLD FAILED: %s missing from results", metric_name)
            passed = False
            continue
        try:
            actual = _metric_number(metrics[metric_name], fraction=fraction)
        except ValueError as exc:
            logger.error("THRESHOLD FAILED: %s invalid score: %s", metric_name, exc)
            passed = False
            continue
        if actual < min_value:
            logger.error(
                "THRESHOLD FAILED: %s = %s (min: %s)",
                metric_name,
                actual,
                min_value,
            )
            passed = False
        else:
            logger.info(
                "Threshold passed: %s = %s (min: %s)",
                metric_name,
                actual,
                min_value,
            )

    return passed


def eval_quality_check(
    tag: str = "nightly",
    thresholds: dict[str, float] | None = None,
) -> bool:
    """Run evaluation and check quality thresholds.

    Args:
        tag: Label for this eval run (e.g., "nightly", "pr-123").
        thresholds: Optional custom thresholds. Uses DEFAULT_THRESHOLDS if None.

    Returns:
        True if all thresholds pass, False otherwise.
    """
    import mlflow

    from plotlot.config import settings
    from plotlot.observability.prompts import list_prompts, log_prompt_to_run

    mlflow.set_tracking_uri(settings.mlflow_tracking_uri)
    mlflow.set_experiment(settings.mlflow_experiment_name)

    golden_data = load_golden_data()
    metrics = run_scorers(golden_data)
    passed = check_thresholds(metrics, thresholds)

    # Log results to MLflow
    with mlflow.start_run(run_name=f"eval_{tag}"):
        # Tag all registered prompt versions for reproducibility
        prompt_tags = {
            "eval_tag": tag,
            "eval_type": "offline",
            "quality_gate": "passed" if passed else "failed",
        }
        for p in list_prompts():
            prompt_tags[f"prompt_{p['name']}_version"] = p["version"]
        mlflow.set_tags(prompt_tags)

        # Log every registered prompt as an artifact
        for p in list_prompts():
            log_prompt_to_run(p["name"])

        for key, val in metrics.items():
            if isinstance(val, (int, float)):
                mlflow.log_metric(key.replace("/", "_"), val)

        mlflow.set_tag("status", "completed")

    return passed


if __name__ == "__main__":
    result = eval_quality_check(tag="manual")
    sys.exit(0 if result else 1)
