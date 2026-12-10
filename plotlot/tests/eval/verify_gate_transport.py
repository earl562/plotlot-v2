"""Exercise the real MLflow-to-CLI exit boundary with one explicitly synthetic case.

This is a gate transport probe, not a property accuracy benchmark. The optional
fault injection removes one actual scorer; no evaluator results are mocked.
Its nonzero exit propagates unchanged so a hosted job can demonstrate rejection.
"""

import argparse
import json
import os
from pathlib import Path
import socket
import sys
import tempfile
import time
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[2]


def deny_network(*_args: object, **_kwargs: object) -> None:
    raise RuntimeError("External sockets are disabled in the synthetic gate probe")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--omit-municipality", action="store_true")
    args = parser.parse_args()
    sys.path.insert(0, str(ROOT))
    sys.path.insert(0, str(ROOT / "src"))
    started = time.monotonic()
    previous = Path.cwd()
    with tempfile.TemporaryDirectory(prefix="plotlot-gate-") as scratch:
        os.chdir(scratch)
        try:
            os.environ.update(
                MLFLOW_TRACKING_URI=f"sqlite:///{scratch}/probe.db",
                MLFLOW_ENABLE_TELEMETRY="false",
                PLOTLOT_ENVIRONMENT="test",
                PLOTLOT_USE_CODEX_OAUTH="false",
                MLFLOW_GENAI_EVAL_MAX_WORKERS="1",
                MLFLOW_GENAI_EVAL_MAX_SCORER_WORKERS="1",
                MLFLOW_ASYNC_TRACE_LOGGING_MAX_WORKERS="1",
            )
            with (
                patch.object(socket.socket, "connect", deny_network),
                patch.object(socket.socket, "connect_ex", deny_network),
                patch.object(socket.socket, "sendto", deny_network),
            ):
                from scripts import ci_eval_gate
                from tests.eval import scorers

                sample = Path(scratch) / "synthetic.json"
                sample.write_text(
                    json.dumps(
                        [
                            {
                                "inputs": {"address": "synthetic subject, not a real parcel"},
                                "outputs": {
                                    "municipality": "synthetic",
                                    "county": "synthetic",
                                    "confidence": "high",
                                    "zoning_district": "test",
                                    "max_units": 3,
                                    "governing_constraint": "test",
                                    "has_summary": True,
                                    "has_allowed_uses": True,
                                    "num_sources": 1,
                                    "numeric_params": {"setback_front_ft": 15},
                                },
                                "expectations": {
                                    "municipality": "synthetic",
                                    "confidence_min": "high",
                                    "zoning_district": "test",
                                    "max_units": 3,
                                    "governing_constraint": "test",
                                    "numeric_params": {"setback_front_ft": 15},
                                },
                            }
                        ]
                    ),
                    encoding="utf-8",
                )
                selected = [
                    scorer
                    for scorer in scorers.ALL_SCORERS
                    if not args.omit_municipality or scorer.name != "municipality_match"
                ]
                if args.omit_municipality and len(selected) != len(scorers.ALL_SCORERS) - 1:
                    raise RuntimeError(
                        "Fault injection must remove exactly one municipality scorer"
                    )
                with (
                    patch.object(scorers, "ALL_SCORERS", selected),
                    patch.object(ci_eval_gate, "GOLDEN_DATA_PATH", sample),
                    patch.object(sys, "argv", ["ci_eval_gate.py", "--tag", "synthetic-transport"]),
                ):
                    ci_eval_gate.main()
        finally:
            os.chdir(previous)
            print(f"Synthetic gate transport elapsed seconds: {time.monotonic() - started:.3f}")


if __name__ == "__main__":
    main()
