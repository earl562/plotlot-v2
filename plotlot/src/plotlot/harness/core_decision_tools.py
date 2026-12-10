"""Transport-neutral deterministic decision tools for the PlotLot harness.

These handlers are the shared execution seam for REST, MCP, chat, and future
agent-run adapters. They call existing deterministic domain functions and never
depend on HTTP requests, SSE envelopes, browser state, or chat session memory.
"""

from __future__ import annotations

import asyncio
import math
import re
from typing import Any, Literal

from plotlot.core.types import ZoningReport

from plotlot.harness.runtime import HarnessRuntime
from plotlot.land_use.models import ToolContext

MAX_SCREEN_ADDRESSES = 20


def _optional_number(args: dict[str, Any], key: str) -> float | None:
    value = args.get(key)
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)
    return None


def _positive_int(args: dict[str, Any], key: str) -> int | None:
    value = args.get(key)
    if isinstance(value, (int, float)) and not isinstance(value, bool) and value > 0:
        return int(value)
    return None


def _bounded_int(value: Any, *, default: int, minimum: int, maximum: int) -> int:
    if isinstance(value, bool):
        return default
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        return default
    return max(minimum, min(parsed, maximum))


async def handle_calculate(args: dict[str, Any], context: ToolContext) -> dict[str, Any]:
    """Evaluate arithmetic with the sandboxed deterministic calculator."""

    del context
    from plotlot.pipeline.safe_calc import CalcError, safe_calculate

    expression = str(args.get("expression") or "").strip()
    if not expression:
        return {
            "status": "error",
            "expression": expression,
            "message": "expression is required",
        }

    try:
        result = safe_calculate(expression)
    except CalcError as exc:
        return {
            "status": "error",
            "expression": expression,
            "message": (
                f"Could not evaluate the expression: {exc}. "
                "Pass arithmetic only using numbers, parentheses, and + - * / // % **."
            )[:300],
        }

    value: float | int = int(result) if result == int(result) else round(result, 4)
    return {"status": "success", "expression": expression, "result": value}


def _serialize_upzoning_scenario(scenario: Any) -> dict[str, Any] | None:
    if scenario is None:
        return None
    return {
        "name": scenario.name,
        "yield_count": scenario.yield_count,
        "yield_basis": scenario.yield_basis,
        "value_per_yield": round(scenario.value_per_yield),
        "gross_value": round(scenario.gross_value),
        "instant_equity": round(scenario.instant_equity),
        "formula": scenario.formula,
    }


async def handle_analyze_upzoning(args: dict[str, Any], context: ToolContext) -> dict[str, Any]:
    """Compare by-right and target entitlement yields using supplied inputs only."""

    del context
    from plotlot.pipeline.upzoning import analyze_upzoning

    lot_sqft = _optional_number(args, "lot_sqft")
    if not lot_sqft or lot_sqft <= 0:
        return {
            "status": "error",
            "message": "A positive lot_sqft is required for upzoning analysis.",
        }

    analysis = analyze_upzoning(
        lot_sqft=lot_sqft,
        value_per_lot=_optional_number(args, "value_per_lot"),
        purchase_price=_optional_number(args, "purchase_price") or 0.0,
        entitlement_soft_costs=_optional_number(args, "entitlement_soft_costs") or 0.0,
        baseline_yield=_positive_int(args, "baseline_yield"),
        upzoned_yield=_positive_int(args, "upzoned_yield"),
        baseline_min_lot_area_sqft=_optional_number(args, "baseline_min_lot_area_sqft"),
        upzoned_min_lot_area_sqft=_optional_number(args, "upzoned_min_lot_area_sqft"),
        yield_basis=str(args.get("yield_basis") or "buildable lots"),
        min_lot_width_ft=_optional_number(args, "min_lot_width_ft"),
        lot_frontage_ft=_optional_number(args, "lot_frontage_ft"),
        value_source="comps" if args.get("value_source") == "comps" else "override",
    )

    return {
        "status": "success",
        "all_in_basis": round(analysis.all_in_basis),
        "value_source": analysis.value_source,
        "baseline": _serialize_upzoning_scenario(analysis.baseline),
        "upzoned": _serialize_upzoning_scenario(analysis.upzoned),
        "value_uplift": round(analysis.value_uplift),
        "equity_created": round(analysis.equity_created),
        "cost_per_yield": round(analysis.cost_per_yield),
        "exit_options": list(analysis.exit_options),
        "notes": list(analysis.notes),
        "warnings": list(analysis.warnings),
        "grounding_note": (
            "Equity is calculated only from the supplied target yield, per-yield value, "
            "purchase price, and entitlement costs. Missing values are not estimated."
        ),
    }


def _withheld() -> dict[str, str]:
    # No legacy report or ToolContext approval ID attests a current released revision.
    return {"status": "withheld", "reason": "no-released-revision"}


def _place(value: object) -> str | None:
    # Names, not narrative notes or arbitrary provider records.
    return (
        value
        if isinstance(value, str)
        and re.fullmatch(r"[A-Za-zÀ-ÖØ-öø-ÿ][A-Za-zÀ-ÖØ-öø-ÿ .'-]{0,79}", value)
        else None
    )


def _number(value: object, low: float, high: float) -> float | None:
    if (
        isinstance(value, bool)
        or not isinstance(value, (float, int))
        or not low <= value <= high
        or not math.isfinite(value)
    ):
        return None
    return value


def serialize_analysis_report(report: ZoningReport, *, address: str) -> dict[str, Any]:
    """A legacy fact-only projection, never an evaluator result or release authority."""
    record, density, verification = (
        report.property_record,
        report.density_analysis,
        report.extraction_verification,
    )
    checked = (
        verification is not None
        and verification.overall == "verified"
        and not verification.offer_is_provisional
    )
    units = (
        density.max_units
        if checked and density and type(density.max_units) is int and density.max_units >= 0
        else None
    )
    flood = report.site_risk.flood_zone if report.site_risk else None
    zone = (
        flood.zone
        if flood
        and re.fullmatch(
            r"(?:A(?:[1-9]|[12][0-9]|30|E|H|O|R|99)?|V(?:[1-9]|[12][0-9]|30|E)?|[BCDX])",
            flood.zone or "",
        )
        else None
    )
    area = _number(record.lot_size_sqft, 0, 1e13) if record else None
    lot_source = (
        record.lot_size_source
        if record and record.lot_size_source in ("assessor", "geometry")
        else None
    )
    return {
        "status": "success",
        "address": address,
        "municipality": _place(report.municipality),
        "county": _place(report.county),
        "state": report.state if re.fullmatch(r"[A-Z]{2}", report.state or "") else None,
        "lat": _number(report.lat, -90, 90),
        "lng": _number(report.lng, -180, 180),
        "zoning_code": report.zoning_district
        if re.fullmatch(r"[A-Za-z][A-Za-z0-9./()-]{0,23}", report.zoning_district or "")
        else None,
        "lot_size_sqft": area if area and lot_source else None,
        "lot_size_source": lot_source,
        "by_right": {
            "max_units": units,
            "verification": "extraction-checked-only" if units is not None else "unverified",
            "legal_capacity": "not-adjudicated",
        },
        "flood_zone": zone,
        "flood_risk": flood.risk_level
        if flood and zone and flood.risk_level in ("high", "moderate", "minimal")
        else None,
        "valuation": _withheld(),
    }


async def handle_analyze_property(args: dict[str, Any], context: ToolContext) -> dict[str, Any]:
    """Run the existing deep deterministic property pipeline for one address."""

    del context
    from plotlot.pipeline.analyze import analyze_property_deep

    address = str(args.get("address") or "").strip()
    if not address:
        return {"status": "error", "message": "An address is required."}

    try:
        report = await analyze_property_deep(address)
        if report is None:
            return {"status": "not_found", "message": "Property could not be analyzed."}
        return serialize_analysis_report(report, address=address)
    except Exception:
        return {"status": "error", "message": "Property analysis is temporarily unavailable."}


def _normalized_addresses(raw: Any) -> list[str]:
    if not isinstance(raw, list):
        return []

    unique: list[str] = []
    seen: set[str] = set()
    for value in raw:
        if not isinstance(value, str):
            continue
        address = value.strip()
        key = address.casefold()
        if not address or key in seen:
            continue
        seen.add(key)
        unique.append(address)
        if len(unique) >= MAX_SCREEN_ADDRESSES:
            break
    return unique


def _screen_reasons(row: dict[str, Any], args: dict[str, Any]) -> list[str]:
    reasons = []
    for key, field in (
        ("states", "state"),
        ("counties", "county"),
        ("zoning_prefixes", "zoning_code"),
    ):
        wanted = args.get(key)
        if not wanted:
            continue
        actual = (row[field] or "").casefold()
        criteria = [s.strip().casefold() for s in wanted if isinstance(s, str) and s.strip()]
        if key == "counties":
            actual = actual.removesuffix(" county")
            criteria = [s.removesuffix(" county") for s in criteria]
        match = bool(actual) and (
            any(actual.startswith(s) for s in criteria)
            if key == "zoning_prefixes"
            else actual in criteria
        )
        if not match:
            reasons.append(field + "-not-matched")
    for key, v in (
        ("min_lot_sqft", row["lot_size_sqft"]),
        ("max_lot_sqft", row["lot_size_sqft"]),
        ("min_units", row["by_right"]["max_units"]),
    ):
        cutoff = args.get(key)
        if cutoff is not None and (
            v is None or (v > cutoff if key.startswith("max") else v < cutoff)
        ):
            reasons.append(key + "-not-matched")
    if args.get("exclude_high_flood_risk") and row["flood_risk"] not in ("minimal", "moderate"):
        reasons.append("flood-risk-high-or-unknown")
    if (
        args.get("require_verified")
        and row["by_right"]["verification"] != "extraction-checked-only"
    ):
        reasons.append("extraction-not-verified")
    return reasons


async def screen_property_facts(
    address: str, args: dict[str, Any]
) -> tuple[Literal["qualified", "rejected", "error"], dict[str, Any]]:
    """Project and filter one address without price-derived data; callers own concurrency."""
    from plotlot.pipeline.analyze import analyze_property_full

    if args.get("min_residual") is not None:
        return "error", {"address": address, "error": "price-filter-withheld"}
    try:
        report = await asyncio.wait_for(analyze_property_full(address, with_comps=False), 90.0)
        if report is None:
            return "error", {"address": address, "error": "property-unavailable"}
        row = serialize_analysis_report(report, address=address)
        reasons = _screen_reasons(row, args)
        facts = {
            "address": address,
            "max_units": row["by_right"]["max_units"],
            "verification": row["by_right"]["verification"],
            "legal_capacity": "not-adjudicated",
            "zoning": row["zoning_code"],
            "county": row["county"],
            "state": row["state"],
            "lot_size_sqft": row["lot_size_sqft"],
        }
        if reasons:
            return "rejected", {**facts, "reasons": reasons}
        return "qualified", facts
    except Exception:
        return "error", {"address": address, "error": "property-unavailable"}


async def handle_screen_properties(args: dict[str, Any], context: ToolContext) -> dict[str, Any]:
    """Only factual criteria may select or order legacy results. Never rank or truncate by budget."""
    del context

    addresses = _normalized_addresses(args.get("addresses"))
    if not addresses:
        return {"status": "error", "message": "Provide at least one address to screen."}
    if args.get("min_residual") is not None:
        return {
            "status": "error",
            "message": "Acquisition-price filters require a released decision.",
            "valuation": _withheld(),
        }
    sem = asyncio.Semaphore(4)

    async def one(address: str):
        async with sem:
            return await screen_property_facts(address, args)

    # gather yields input order regardless of scheduling/latency; apply cap only afterwards.
    rows = await asyncio.gather(*(one(a) for a in addresses))
    groups = {
        status: [row for kind, row in rows if kind == status]
        for status in ("qualified", "rejected", "error")
    }
    cap = _bounded_int(args.get("max_results"), default=25, minimum=1, maximum=100)
    return {
        "status": "success",
        "screened": len(rows),
        "order": "input-order",
        "valuation": _withheld(),
        "qualified_count": len(groups["qualified"]),
        "qualified": groups["qualified"][:cap],
        "rejected_count": len(groups["rejected"]),
        "rejected_sample": [
            {"address": row["address"], "reasons": row["reasons"]} for row in groups["rejected"][:5]
        ],
        "error_count": len(groups["error"]),
        "error_sample": groups["error"][:5],
    }


def register_core_decision_tools(runtime: HarnessRuntime) -> None:
    """Register the core product decisions on a shared harness runtime."""

    runtime.register("analyze_property", handle_analyze_property)
    runtime.register("calculate", handle_calculate)
    runtime.register("analyze_upzoning", handle_analyze_upzoning)
    runtime.register("screen_properties", handle_screen_properties)
