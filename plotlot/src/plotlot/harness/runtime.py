"""Harness runtime boundary.

This is intentionally minimal: it exists to ensure every tool call is routed
through policy authorization and produces a structured result that transport
adapters (REST/chat/MCP) can render.
"""

from __future__ import annotations

import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from time import monotonic_ns
from typing import Any

from plotlot.harness.events import EventKind, HarnessEvent
from plotlot.harness.policy import HarnessPolicyEngine
from plotlot.harness.tool_registry import tool_exists
from plotlot.land_use.models import PolicyDecision, ToolContext

ToolHandler = Callable[[dict[str, Any], ToolContext], Awaitable[dict[str, Any]]]


@dataclass(frozen=True)
class ToolCallResult:
    tool_name: str
    decision: PolicyDecision
    status: str
    result: dict[str, Any] | None = None
    message: str | None = None


class HarnessRuntime:
    """Orchestrates governed tool execution."""

    def __init__(
        self,
        *,
        policy: HarnessPolicyEngine | None = None,
        handlers: dict[str, ToolHandler] | None = None,
        event_sink: Callable[[HarnessEvent], None] | None = None,
    ) -> None:
        self._policy = policy or HarnessPolicyEngine()
        self._handlers = dict(handlers) if handlers is not None else {}
        self._event_sink = event_sink

        # A runtime with no explicit handler map is a production PlotLot runtime,
        # so bootstrap the intrinsic decision tools once here. Tests and embedded
        # callers that supply a handler map remain fully isolated.
        if handlers is None:
            from plotlot.harness.core_decision_tools import register_core_decision_tools

            register_core_decision_tools(self)

    def _emit(
        self,
        *,
        kind: EventKind,
        payload: dict[str, Any],
        buffer: list[HarnessEvent] | None,
    ) -> None:
        event = HarnessEvent(kind=kind, id=str(uuid.uuid4()), payload=payload)
        if buffer is not None:
            buffer.append(event)
        if self._event_sink is not None:
            try:
                self._event_sink(event)
            except Exception:
                # Never let event emission break tool execution.
                return

    def register(self, tool_name: str, handler: ToolHandler) -> None:
        self._handlers[tool_name] = handler

    def has_handler(self, tool_name: str) -> bool:
        return tool_name in self._handlers

    async def call_tool(
        self,
        *,
        tool_name: str,
        tool_args: dict[str, Any],
        context: ToolContext,
        approval_id: str | None = None,
        events: list[HarnessEvent] | None = None,
    ) -> ToolCallResult:
        # Only the server's canonical attempt UUID and registered tool names travel
        # to trace sinks. Caller labels, approval handles and inputs may be private.
        try:
            candidate = uuid.UUID(context.tool_run_id or "")
        except ValueError:
            candidate = None
        attempt = (
            candidate
            if candidate and candidate.version == 4 and str(candidate) == context.tool_run_id
            else uuid.uuid4()
        )
        known = tool_exists(tool_name)
        trace = {"attempt_id": str(attempt), "tool_name": tool_name if known else "unknown"}
        started = monotonic_ns()
        self._emit(kind="tool_call", payload=dict(trace), buffer=events)

        def finished(result: ToolCallResult) -> ToolCallResult:
            self._emit(
                kind="tool_result",
                payload={
                    **trace,
                    "status": result.status,
                    "duration_ms": (monotonic_ns() - started) // 1_000_000,
                },
                buffer=events,
            )
            return result

        if not known:
            return finished(
                ToolCallResult(
                    tool_name="unknown",
                    decision=PolicyDecision(allowed=False, reason="unknown tool"),
                    status="unknown_tool",
                    message="Unknown tool",
                )
            )

        handler = self._handlers.get(tool_name)
        if handler is None:
            return finished(
                ToolCallResult(
                    tool_name=tool_name,
                    decision=PolicyDecision(
                        allowed=False, reason="tool is not implemented in this runtime"
                    ),
                    status="unavailable",
                    message=f"No handler registered for {tool_name}",
                )
            )

        decision = self._policy.authorize(
            tool_name=tool_name, context=context, approval_id=approval_id
        )
        if decision.approval_required:
            result = ToolCallResult(
                tool_name=tool_name,
                decision=decision,
                status="pending_approval",
                message=decision.reason,
            )
            self._emit(
                kind="approval_required",
                payload=dict(trace),
                buffer=events,
            )
            return finished(result)
        if not decision.allowed:
            result = ToolCallResult(
                tool_name=tool_name,
                decision=decision,
                status="blocked",
                message=decision.reason,
            )
            return finished(result)

        try:
            handler_result = await handler(tool_args, context)
        except Exception:
            # A provider may have put a credential or private query in its error.
            # Dispatch is not retry-safe just because the integration raised.
            return finished(
                ToolCallResult(
                    tool_name=tool_name,
                    decision=decision,
                    status="error",
                    message="Tool execution could not be confirmed.",
                )
            )
        return finished(
            ToolCallResult(
                tool_name=tool_name,
                decision=decision,
                status="ok",
                result=handler_result,
            )
        )
