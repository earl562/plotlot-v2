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
import logging
import os
import sys
from pathlib import Path

# Add project root so imports work
PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT / "src"))
sys.path.insert(0, str(PROJECT_ROOT))


def main() -> int:
    # Bound concurrent trace writes when CI uses the local SQLite store.
    os.environ.setdefault("MLFLOW_GENAI_EVAL_MAX_WORKERS", "2")
    os.environ.setdefault("MLFLOW_GENAI_EVAL_MAX_SCORER_WORKERS", "2")
    os.environ.setdefault("MLFLOW_ASYNC_TRACE_LOGGING_MAX_WORKERS", "1")
    from plotlot.pipeline.eval_flow import eval_quality_check

    parser = argparse.ArgumentParser(description="CI eval quality gate")
    parser.add_argument("--tag", default="ci", help="Tag for this eval run")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    passed = eval_quality_check(tag=args.tag)
    print(f"Quality gate {args.tag}: {'PASS' if passed else 'FAIL'}")
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
