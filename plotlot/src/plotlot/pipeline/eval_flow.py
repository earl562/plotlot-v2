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
from pathlib import Path

logger = logging.getLogger(__name__)


GOLDEN_DATA_PATH = (
    Path(__file__).resolve().parent.parent.parent.parent / "tests" / "eval" / "golden_data.json"
)

# Minimum acceptable metric values — below these, the eval fails
DEFAULT_THRESHOLDS = {
    "report_completeness/mean": 0.7,
    "numeric_extraction_accuracy/mean": 1.0,
    "setback_accuracy/mean": 1.0,
    "municipality_match/mean": 1.0,
    "zoning_district_match/mean": 1.0,
    "max_units_match/mean": 1.0,
    "governing_constraint_match/mean": 1.0,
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

    # Expected abstentions are checked separately. These scorers require a report.
    reports = [row for row in golden_data if not row["expectations"].get("expect_error")]
    result = mlflow.genai.evaluate(data=reports, scorers=ALL_SCORERS)
    if result.result_df is None or len(result.result_df) != len(reports):
        logger.error("Evaluation did not return one result per required report")
        return {}
    metrics = result.metrics or {}
    logger.info("Eval metrics: %s", metrics)
    return metrics


def compare_parameters(outputs: dict, expected: dict, tolerance: float) -> dict[str, str]:
    """Compare labeled dimensions once for the release gate and MLflow reports."""
    actual = outputs.get("numeric_params")
    results: dict[str, str] = {}
    for name, target in expected.items():
        value = actual.get(name) if isinstance(actual, dict) else None
        if value is None:
            results[name] = "MISSING"
        elif (
            not all(
                type(n) in (float, int) and math.isfinite(n) for n in (target, value, tolerance)
            )
            or tolerance < 0
        ):
            results[name] = "INVALID"
        elif abs(value - target) > abs(target) * tolerance:
            results[name] = f"MISMATCH (expected {target}, got {value})"
        else:
            results[name] = "OK"
    return results


def check_cases(data: list[dict]) -> bool:
    """Reject critical mismatches even when aggregate scores look healthy."""
    if not data:
        logger.error("No cases to evaluate")
        return False
    seen: set[str] = set()
    passed = True
    for row in data:
        address = row.get("inputs", {}).get("address")
        expected = row.get("expectations")
        if not address or address in seen or not expected or "outputs" not in row:
            logger.error("Invalid or duplicate evaluation case: %r", address)
            return False
        seen.add(address)
        actual = row["outputs"]
        if expected.get("expect_error"):
            if actual is not None:
                logger.error("%s: expected abstention", address)
                passed = False
            continue
        if not isinstance(actual, dict) or not expected.get("county"):
            logger.error("%s: missing report or expected jurisdiction", address)
            return False
        params = expected.get("numeric_params", {})
        if not isinstance(params, dict):
            logger.error("%s: invalid numeric expectations", address)
            return False
        for field, result in compare_parameters(
            actual, params, expected.get("numeric_tolerance", 0.1)
        ).items():
            if result != "OK":
                logger.error("%s: %s %s", address, field, result)
                passed = False
        for key in (
            "county",
            "municipality",
            "zoning_district",
            "max_units",
            "governing_constraint",
        ):
            if key not in expected:
                continue
            value = actual.get(key)
            target = expected[key]
            if isinstance(target, str) and isinstance(value, str):
                value, target = value.strip().casefold(), target.strip().casefold()
            if isinstance(value, bool) or value != target:
                logger.error("%s: %s expected %r, got %r", address, key, target, value)
                passed = False
    return passed


def check_thresholds(
    metrics: dict,
    thresholds: dict[str, float] | None = None,
) -> bool:
    """Check if all metrics meet minimum thresholds.

    Returns:
        True if all thresholds pass, False otherwise.
    """
    if thresholds is None:
        thresholds = DEFAULT_THRESHOLDS
    passed = True

    for metric_name, min_value in thresholds.items():
        actual = metrics.get(metric_name)
        if (
            isinstance(actual, bool)
            or not isinstance(actual, (int, float))
            or not math.isfinite(actual)
            or not 0 <= actual <= 1
        ):
            logger.error("Missing or invalid required metric %s: %r", metric_name, actual)
            passed = False
            continue
        if actual < min_value:
            logger.error(
                "THRESHOLD FAILED: %s = %.4f (min: %.4f)",
                metric_name,
                actual,
                min_value,
            )
            passed = False
        else:
            logger.info(
                "Threshold passed: %s = %.4f (min: %.4f)",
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
    golden_data = load_golden_data()
    if not check_cases(golden_data):
        return False

    import mlflow

    from plotlot.observability.prompts import list_prompts, log_prompt_to_run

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
