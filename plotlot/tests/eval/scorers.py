"""Deterministic scorers for PlotLot evaluation.

All 8 scorers are pure functions — no LLM calls, no network, no DB.
They compare pipeline outputs against golden expectations using exact
match or numeric tolerance.

Usage:
    from tests.eval.scorers import ALL_SCORERS
    result = mlflow.genai.evaluate(data=..., scorers=ALL_SCORERS)
"""

from mlflow.entities import Feedback
from mlflow.genai.scorers import scorer

from plotlot.pipeline.eval_flow import compare_parameters

# Confidence level ordering for comparison
_CONFIDENCE_LEVELS = {"high": 3, "medium": 2, "low": 1}


@scorer
def zoning_district_match(outputs: dict, expectations: dict) -> bool | None:
    """Exact match on zoning district code (case-insensitive)."""
    if "zoning_district" not in expectations:
        return None
    expected = expectations.get("zoning_district", "")
    actual = outputs.get("zoning_district", "")
    return bool(actual.strip().lower() == expected.strip().lower())


@scorer
def municipality_match(outputs: dict, expectations: dict) -> bool | None:
    """Exact match on municipality name (case-insensitive)."""
    if "municipality" not in expectations:
        return None
    expected = expectations.get("municipality", "")
    actual = outputs.get("municipality", "")
    return bool(actual.strip().lower() == expected.strip().lower())


@scorer
def max_units_match(outputs: dict, expectations: dict) -> bool | None:
    """Exact match on calculated max units."""
    if "max_units" not in expectations:
        return None
    expected = expectations.get("max_units")
    actual = outputs.get("max_units")
    if expected is None or actual is None:
        return False
    return not isinstance(actual, bool) and actual == expected


@scorer
def governing_constraint_match(outputs: dict, expectations: dict) -> bool | None:
    """Exact match on governing constraint name."""
    if "governing_constraint" not in expectations:
        return None
    expected = expectations.get("governing_constraint", "")
    actual = outputs.get("governing_constraint", "")
    return bool(actual.strip().lower() == expected.strip().lower())


def _numeric_feedback(
    name: str, outputs: dict, expectations: dict, targets: dict
) -> Feedback | None:
    if not targets:
        return None
    results = compare_parameters(outputs, targets, expectations.get("numeric_tolerance", 0.1))
    matches = sum(result == "OK" for result in results.values())
    return Feedback(
        name=name,
        value=matches / len(results),
        rationale=", ".join(f"{key}: {result}" for key, result in results.items()),
    )


@scorer
def numeric_extraction_accuracy(outputs: dict, expectations: dict) -> Feedback | None:
    """Fraction of labeled dimensions within the case's tolerance."""
    return _numeric_feedback(
        "numeric_extraction_accuracy", outputs, expectations, expectations.get("numeric_params", {})
    )


@scorer
def confidence_acceptable(outputs: dict, expectations: dict) -> bool:
    """Confidence meets or exceeds expected minimum."""
    expected_min = expectations.get("confidence_min", "low")
    actual = outputs.get("confidence", "low")
    return _CONFIDENCE_LEVELS.get(actual, 0) >= _CONFIDENCE_LEVELS.get(expected_min, 0)


@scorer
def report_completeness(outputs: dict, expectations: dict) -> Feedback:
    """Fraction of required report fields that are populated (0.0–1.0).

    Checks: zoning_district, municipality, county, confidence, has_summary,
    has_allowed_uses, num_sources > 0.
    """
    checks = {
        "zoning_district": bool(outputs.get("zoning_district")),
        "municipality": bool(outputs.get("municipality")),
        "county": bool(outputs.get("county")),
        "confidence": outputs.get("confidence") in ("high", "medium", "low"),
        "has_summary": bool(outputs.get("has_summary")),
        "has_allowed_uses": bool(outputs.get("has_allowed_uses")),
        "has_sources": (outputs.get("num_sources") or 0) > 0,
    }

    passed = sum(checks.values())
    total = len(checks)
    score = passed / total if total > 0 else 0.0

    failed = [k for k, v in checks.items() if not v]
    rationale = f"{passed}/{total} fields populated"
    if failed:
        rationale += f". Missing: {', '.join(failed)}"

    return Feedback(name="report_completeness", value=score, rationale=rationale)


@scorer
def setback_accuracy(outputs: dict, expectations: dict) -> Feedback | None:
    """Score only cases with a front, side or rear setback to check."""
    params = expectations.get("numeric_params", {})
    targets = {
        key: params[key]
        for key in ("setback_front_ft", "setback_side_ft", "setback_rear_ft")
        if key in params
    }
    return _numeric_feedback("setback_accuracy", outputs, expectations, targets)


ALL_SCORERS = [
    zoning_district_match,
    municipality_match,
    max_units_match,
    governing_constraint_match,
    numeric_extraction_accuracy,
    setback_accuracy,
    confidence_acceptable,
    report_completeness,
]
