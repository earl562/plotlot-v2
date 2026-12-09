"""Structured JSON logging with async-safe correlation IDs.

Production pattern: every log line is JSON with a correlation_id that
traces a single request across all async functions it touches. This is
what Datadog, Grafana Loki, and CloudWatch expect for log aggregation.
"""

import json
import logging
from contextvars import ContextVar
from datetime import datetime, timezone
from dataclasses import dataclass
from uuid import UUID

# Async-safe correlation ID — propagates through await chains automatically
correlation_id: ContextVar[str] = ContextVar("correlation_id", default="")


def get_correlation_id() -> str:
    """Return the current correlation ID, or empty string if not set."""
    return correlation_id.get()


@dataclass(frozen=True, slots=True)
class RunnerObservation:
    """Only values derived from a host reservation, bounded operation, and monotonic clock."""

    engine_run_id: UUID
    operation: str
    outcome: str
    reason: str
    duration_ms: int

    def fields(self) -> dict[str, str | int]:
        # Do not stringify unvalidated objects, exception messages, or a substituted
        # child result. Unknown enum members degrade to a constant, never free text.
        reasons = {
            "unsupported-scope",
            "run-window-invalid",
            "identity-conflict",
            "identity-unavailable",
            "identity-ambiguous",
            "requested-scope-complete",
            "invalid-input",
            "not-found",
            "stale-revision",
            "idempotency-conflict",
            "run-binding-conflict",
            "integrity-failed",
            "unsafe-role",
            "engine-unavailable",
            "timeout",
            "invalid-frame",
            "process-error",
            "not-configured",
            "cancelled",
            "unexpected",
            "runner-busy",
        }
        if (
            not isinstance(self.engine_run_id, UUID)
            or self.engine_run_id.version != 4
            or self.operation not in ("read", "execute")
            or self.outcome not in ("recorded", "failed", "not-dispatched")
            or type(self.duration_ms) is not int
            or not 0 <= self.duration_ms < 2**53
        ):
            return {}
        return {
            "run_id": "engrun_" + str(UUID(int=self.engine_run_id.int)),
            "operation": self.operation,
            "outcome": self.outcome,
            "reason": self.reason if self.reason in reasons else "unexpected",
            "duration_ms": self.duration_ms,
        }


def observe_runner(event: RunnerObservation) -> None:
    logger = logging.getLogger("plotlot.observability.identity_runner")
    logger.log(
        logging.INFO if event.outcome == "recorded" else logging.WARNING,
        "identity.runner.attempt",
        extra={"runner_observation": event},
    )


class JSONFormatter(logging.Formatter):
    """Format log records as single-line JSON."""

    def format(self, record: logging.LogRecord) -> str:
        log_entry = {
            "timestamp": datetime.fromtimestamp(record.created, tz=timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }

        cid = correlation_id.get()
        if isinstance(cid, str) and len(cid) == 36:
            try:
                issued = UUID(cid)
            except ValueError:
                issued = None
            if issued is not None and issued.version == 4 and str(issued) == cid:
                log_entry["correlation_id"] = cid

        if record.exc_info and record.exc_info[1]:
            log_entry["exception"] = self.formatException(record.exc_info)

        event = getattr(record, "runner_observation", None)
        if type(event) is RunnerObservation:
            log_entry.update(event.fields())
        else:
            duration = getattr(record, "duration_ms", None)
            if type(duration) is int and 0 <= duration < 2**53:
                log_entry["duration_ms"] = duration

        return json.dumps(log_entry, default=str)


def setup_logging(json_format: bool = True, level: str = "INFO") -> None:
    """Configure root logger with JSON or text format.

    Args:
        json_format: True for JSON (production), False for text (local dev).
        level: Log level string (DEBUG, INFO, WARNING, ERROR).
    """
    root = logging.getLogger()
    root.setLevel(getattr(logging, level.upper(), logging.INFO))

    # Remove existing handlers to avoid duplicates
    root.handlers.clear()

    handler = logging.StreamHandler()
    if json_format:
        handler.setFormatter(JSONFormatter())
    else:
        handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s"))
    root.addHandler(handler)

    # Quiet noisy libraries
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)
    logging.getLogger("uvicorn.access").setLevel(logging.WARNING)
