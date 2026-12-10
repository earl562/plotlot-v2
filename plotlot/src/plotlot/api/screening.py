"""Stream independent parcel facts and non-price filters. No legacy offer is released."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from itertools import islice
import json
import logging
from typing import Any, Literal

import anyio
from fastapi import APIRouter
from fastapi.responses import StreamingResponse

from plotlot.api.schemas import BuyBoxRequest
from plotlot.harness.core_decision_tools import screen_property_facts

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1/screen", tags=["screening"])

_MAX_ADDRESSES = 100
_HEARTBEAT_SECONDS = 15
_VALUATION = {"status": "withheld", "reason": "no-released-revision"}
type Kind = Literal["qualified", "rejected", "error"]


def _sse(event: str, data: dict[str, Any]) -> str:
    return f"event: {event}\ndata: {json.dumps(data, allow_nan=False)}\n\n"


def _wire_row(address: str, kind: Kind, facts: dict[str, Any]) -> dict[str, Any]:
    if kind == "error":
        return {"address": address, "status": "error", "error": "property-unavailable"}
    row = {
        key: facts.get(key)
        for key in (
            "county",
            "state",
            "lot_size_sqft",
            "max_units",
            "verification",
            "legal_capacity",
        )
    }
    row.update(address=address, status=kind, zoning_district=facts.get("zoning"))
    if kind == "rejected":
        row["reasons"] = facts["reasons"]  # Shared projection emits fixed factual reason codes.
    return row


async def _events(req: BuyBoxRequest) -> AsyncIterator[str]:
    addresses = list(islice(filter(None, map(str.strip, req.addresses)), _MAX_ADDRESSES))
    total = len(addresses)
    yield _sse("start", {"total": total, "valuation": _VALUATION})
    if req.min_residual is not None:
        yield _sse(
            "error",
            {
                "detail": "Acquisition-price filters require a released decision.",
                "valuation": _VALUATION,
            },
        )
        yield _sse("done", {})
        return

    criteria = req.model_dump(
        include={
            "states",
            "counties",
            "zoning_prefixes",
            "min_lot_sqft",
            "max_lot_sqft",
            "min_units",
            "exclude_high_flood_risk",
            "require_verified",
        }
    )
    semaphore = asyncio.Semaphore(max(1, min(8, req.concurrency)))

    async def one(index: int) -> tuple[int, Kind, dict[str, Any]]:
        address = addresses[index]
        async with semaphore:
            kind, facts = await screen_property_facts(address, criteria)
        return index, kind, _wire_row(address, kind, facts)

    tasks = [asyncio.create_task(one(i)) for i in range(total)]
    rows: dict[int, tuple[Kind, dict[str, Any]]] = {}
    try:
        pending = set(tasks)
        while pending:
            ready, pending = await asyncio.wait(
                pending, timeout=_HEARTBEAT_SECONDS, return_when=asyncio.FIRST_COMPLETED
            )
            if not ready:
                yield _sse("heartbeat", {"completed": len(rows), "total": total})
                continue
            # Emit as work completes; simultaneous completions have a stable input-order tie break.
            for index, kind, row in sorted(t.result() for t in ready):
                rows[index] = kind, row
                yield _sse("result", {"completed": len(rows), "total": total, "result": row})

        groups: dict[str, list[dict[str, Any]]] = {"qualified": [], "rejected": [], "error": []}
        for i in range(total):
            kind, row = rows[i]
            groups[kind].append(row)
        # Keep the legacy page/count convention: nonpositive max_results means all.
        qualified = groups["qualified"][: req.max_results if req.max_results > 0 else None]
        yield _sse(
            "summary",
            {
                "qualified": qualified,
                "rejected": groups["rejected"],
                "errors": groups["error"],
                "total": total,
                "qualified_count": len(qualified),
                "order": "input-order",
                "valuation": _VALUATION,
            },
        )
    except Exception:
        logger.warning("Unable to finish fact-only screening stream")
        yield _sse("error", {"detail": "Screening temporarily unavailable."})
    finally:
        # Disconnects cancel the ASGI response. Reap every outstanding lookup before exiting.
        with anyio.CancelScope(shield=True):
            for task in tasks:
                if not task.done():
                    task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
    yield _sse("done", {})


@router.post("")
async def screen(req: BuyBoxRequest) -> StreamingResponse:
    """Stream factual buy-box matches, not acquisition rankings. An acquisition-price
    floor produces a terminal error without a lookup; legacy with_comps requests do
    not enable comparable-sales lookups. Summaries retain the input order.
    """
    return StreamingResponse(
        _events(req), media_type="text/event-stream", headers={"Cache-Control": "private, no-store"}
    )
