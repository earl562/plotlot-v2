#!/usr/bin/env python
"""CI quality gate — exits non-zero if eval metrics drop below thresholds.

Usage:
    uv run python scripts/ci_eval_gate.py
    uv run python scripts/ci_eval_gate.py --tag "pr-123"

Exit codes:
    0 — All thresholds passed
    1 — One or more thresholds failed
"""

import argparse
import json
import sys
from pathlib import Path

# Add project root so imports work
PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT / "src"))
sys.path.insert(0, str(PROJECT_ROOT))

GOLDEN_DATA_PATH = PROJECT_ROOT / "tests" / "eval" / "golden_data.json"


def main() -> None:
    parser = argparse.ArgumentParser(description="CI eval quality gate")
    parser.add_argument("--tag", default="ci", help="Tag for this eval run")
    args = parser.parse_args()

    import mlflow
    import mlflow.genai

    from plotlot.config import settings
    from plotlot.pipeline.eval_flow import check_thresholds
    from tests.eval.scorers import ALL_SCORERS

    # Load golden data
    golden_data = json.loads(GOLDEN_DATA_PATH.read_text())
    print(f"Loaded {len(golden_data)} golden samples")

    # Setup MLflow
    mlflow.set_tracking_uri(settings.mlflow_tracking_uri)
    mlflow.set_experiment(settings.mlflow_experiment_name)

    # Run eval
    result = mlflow.genai.evaluate(data=golden_data, scorers=ALL_SCORERS)
    metrics = result.metrics or {}

    passed = check_thresholds(metrics)
    print(f"Quality Gate — {args.tag}: {'passed' if passed else 'FAILED'}")
    sys.exit(0 if passed else 1)


if __name__ == "__main__":
    main()
