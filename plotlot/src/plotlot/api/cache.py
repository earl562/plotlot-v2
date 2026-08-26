"""Report-level cache backed by PostgreSQL, keyed on parcel identity.

Avoids redundant LLM pipeline runs for repeated queries on the same **parcel**.
Reports are cached with a configurable TTL (default 24h) and a hit counter for
observability dashboards.

**Why the key is not the address.** It used to be. The cache keyed on normalised
address text alone, so "1233 Hueneme Street" and "1233 Hueneme St" were two
parcels: two pipeline runs, two cached reports, two TTLs. That is not merely
wasteful - comps, terrain and LLM extraction are not perfectly deterministic, so
the two reports can disagree, and nothing tells the caller which of them is the
current answer for that piece of ground. A user who reformatted their own query
could watch the unit count change.

The key is now the county's parcel number, scoped by state and county
(``ca:sandiego:1461216100``). A caller still arrives with text, so the address
becomes an *alias*: ``parcel_aliases`` records which spellings resolved to which
parcel, and any spelling already seen reads the one report for that parcel. A
novel spelling still costs one pipeline run - nothing can know two strings name
the same parcel before resolving one of them - but the run then lands on the
existing row rather than forking a second one.

Addresses remain the fallback key for parcels that resolve without a parcel
number, which is why every parcel-key path here degrades to the old behaviour
rather than failing.

The normaliser itself now lives in ``property/identity.py`` and is re-exported
here so existing callers keep working. It is the same function the alias table
uses, which is the point: two notions of "the same address" would reintroduce
the split this module exists to close.
"""

from datetime import datetime, timedelta, timezone
from typing import Any, cast

from sqlalchemy import select, update

from plotlot.property.identity import normalize_address, parcel_key_from_report
from plotlot.storage.db import get_session
from plotlot.storage.models import ReportCache
from plotlot.storage.parcel_identity import record_alias, resolve_alias
from plotlot.security.context import current_tenant_id

CACHE_TTL_HOURS = 24

__all__ = [
    "CACHE_TTL_HOURS",
    "cache_report",
    "get_cached_report",
    "normalize_address",
]


async def get_cached_report(address: str, analysis_type: str = "residential") -> dict | None:
    """Check cache for a valid (non-expired) report.

    Returns the cached report_json dict if found, or None. Increments
    hit_count on cache hit for observability.
    """
    normalized = normalize_address(address)
    workspace_id = current_tenant_id()
    # Has this exact spelling been resolved to a parcel before? If so the lookup
    # is by parcel, and EVERY spelling of that parcel reaches this one report.
    # If not, fall back to the address key - correct, just narrower.
    known_parcel = await resolve_alias(address)
    session = await get_session()
    try:
        identity_clause = (
            ReportCache.parcel_key == known_parcel
            if known_parcel
            else ReportCache.address_normalized == normalized
        )
        result = await session.execute(
            select(ReportCache).where(
                ReportCache.workspace_id == workspace_id,
                identity_clause,
                ReportCache.analysis_type == analysis_type,
                ReportCache.expires_at > datetime.now(timezone.utc),
            )
        )
        # `.first()`, not `.scalar_one_or_none()`: rows written before this column
        # existed can share a parcel, and a cache read must never raise
        # MultipleResultsFound at a caller that would have been served fine.
        cached = result.scalars().first()
        if cached:
            await session.execute(
                update(ReportCache)
                .where(ReportCache.id == cached.id)
                .values(hit_count=ReportCache.hit_count + 1)
            )
            await session.commit()
            report_data: dict[str, Any] = cast(dict, cached.report_json)  # type: ignore[assignment]
            return report_data
        return None
    finally:
        await session.close()


def _should_cache(report: dict) -> bool:
    """Quality gate — don't cache bad results.

    Skip caching when the report has low confidence, missing zoning district,
    or missing numeric params. Prevents polluting the cache with unreliable data.
    """
    if report.get("confidence") == "low":
        return False
    if not report.get("zoning_district"):
        return False
    if report.get("numeric_params") is None:
        return False
    return True


async def cache_report(address: str, report: dict, analysis_type: str = "residential") -> None:
    """Store a report in cache with TTL.

    Uses upsert semantics: if the (address, analysis_type) key already exists,
    the report is replaced and the TTL is reset.

    Quality gate: skips caching low-confidence or incomplete reports.
    """
    if not _should_cache(report):
        import logging

        logging.getLogger(__name__).info(
            "Skipping cache for %s/%s (quality gate: confidence=%s, district=%s, params=%s)",
            address[:40],
            analysis_type,
            report.get("confidence"),
            bool(report.get("zoning_district")),
            report.get("numeric_params") is not None,
        )
        return

    normalized = normalize_address(address)
    workspace_id = current_tenant_id()
    # The parcel the pipeline actually resolved. None when the provider returned
    # no parcel number, in which case this behaves exactly as it did before.
    resolved_parcel = parcel_key_from_report(report)
    session = await get_session()
    try:
        # Match on the parcel first, so a second spelling UPDATES the parcel's one
        # row instead of inserting a divergent twin beside it. The row keeps the
        # first spelling it was created under; that field is provenance, not a key.
        identity_clause = (
            ReportCache.parcel_key == resolved_parcel
            if resolved_parcel
            else ReportCache.address_normalized == normalized
        )
        existing = await session.execute(
            select(ReportCache).where(
                ReportCache.workspace_id == workspace_id,
                identity_clause,
                ReportCache.analysis_type == analysis_type,
            )
        )
        cached = existing.scalars().first()
        if cached:
            cached.report_json = report  # type: ignore[assignment]
            cached.parcel_key = resolved_parcel or cached.parcel_key  # type: ignore[assignment]
            cached.expires_at = datetime.now(timezone.utc) + timedelta(hours=CACHE_TTL_HOURS)  # type: ignore[assignment]
            cached.hit_count = 0  # type: ignore[assignment]
        else:
            session.add(
                ReportCache(
                    workspace_id=workspace_id,
                    address=address,
                    address_normalized=normalized,
                    analysis_type=analysis_type,
                    report_json=report,
                    parcel_key=resolved_parcel,
                    expires_at=datetime.now(timezone.utc) + timedelta(hours=CACHE_TTL_HOURS),
                )
            )
        await session.commit()
    finally:
        await session.close()

    # Recorded AFTER the report is committed: an alias claiming a spelling
    # resolves to a parcel that has no cached report would send the next caller
    # to a miss and cost the run it exists to save.
    if resolved_parcel:
        await record_alias(address, resolved_parcel)
