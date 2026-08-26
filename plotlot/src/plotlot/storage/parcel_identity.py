"""Persistence for parcel identity — the alias table and the external crosswalk.

``property/identity.py`` decides *what* a parcel's identity is; this module is
where that identity is remembered. Split deliberately: the identity rules are a
pure function that tests can hammer without a database, and everything that
touches a session lives here.

Every read and write is workspace-scoped. An identity crosswalk is exactly the
kind of table where a missing tenant predicate leaks one customer's parcels into
another's integration, so the scope is applied in each query rather than left to
the session's RLS setting — which is, today, still inert (``neondb_owner`` holds
``BYPASSRLS``).
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone

from sqlalchemy import select

from plotlot.property.identity import external_record_key, normalize_address
from plotlot.security.context import current_tenant_id
from plotlot.storage.db import get_session
from plotlot.storage.tenant_models import ExternalRecord, ParcelAlias

logger = logging.getLogger(__name__)


async def resolve_alias(address: str) -> str | None:
    """The parcel this exact spelling resolved to last time, if it ever has.

    Returns ``None`` for a spelling never seen before — which is not a failure,
    just the first sighting. The caller falls back to the address key and records
    the alias once the pipeline has resolved a parcel number.

    Never raises into the caller, for the same reason ``record_alias`` does not:
    this is a lookup optimisation layered on a path that is correct without it.
    A missing ``parcel_aliases`` table — a deploy that has not yet run migration
    020 — must degrade to the previous address-keyed behaviour, not fail an
    analysis. Returning ``None`` is exactly that fallback.
    """
    normalized = normalize_address(address)
    if not normalized:
        return None
    try:
        session = await get_session()
        try:
            result = await session.execute(
                select(ParcelAlias.parcel_key).where(
                    ParcelAlias.workspace_id == current_tenant_id(),
                    ParcelAlias.address_normalized == normalized,
                )
            )
            return result.scalar_one_or_none()
        finally:
            await session.close()
    except Exception:
        logger.warning("Parcel alias lookup failed for %r", address[:80], exc_info=True)
        return None


async def record_alias(address: str, parcel_key: str) -> None:
    """Remember that this spelling names this parcel.

    Never raises into the caller. This is a lookup optimisation layered on top of
    a correct-without-it path: losing an alias write costs one redundant pipeline
    run later, while letting the exception escape would fail an analysis that has
    already successfully completed.

    An existing alias is refreshed rather than repointed when the parcel matches,
    and **repointed with a warning when it does not**. A spelling that resolves to
    a different parcel than last time is either a genuine re-plat or a resolver
    bug, and silently keeping the stale mapping would serve the wrong parcel's
    report indefinitely.
    """
    normalized = normalize_address(address)
    if not normalized or not parcel_key:
        return
    try:
        session = await get_session()
        try:
            existing = (
                await session.execute(
                    select(ParcelAlias).where(
                        ParcelAlias.workspace_id == current_tenant_id(),
                        ParcelAlias.address_normalized == normalized,
                    )
                )
            ).scalar_one_or_none()
            if existing is not None:
                if existing.parcel_key != parcel_key:
                    logger.warning(
                        "Address alias %r repointed from parcel %s to %s",
                        normalized[:80],
                        existing.parcel_key,
                        parcel_key,
                    )
                    existing.parcel_key = parcel_key
                existing.last_seen_at = datetime.now(timezone.utc)
            else:
                session.add(
                    ParcelAlias(
                        workspace_id=current_tenant_id(),
                        address_normalized=normalized,
                        address_raw=address[:500],
                        parcel_key=parcel_key,
                    )
                )
            await session.commit()
        finally:
            await session.close()
    except Exception:  # pragma: no cover - defensive; see docstring
        logger.warning("Could not record parcel alias for %r", address[:80], exc_info=True)


async def link_external_record(
    *,
    source_system: str,
    external_id: str,
    parcel_key: str,
    source_address: str | None = None,
) -> str | None:
    """Map a customer system's identifier to a PlotLot parcel.

    Returns the canonical external key that was stored, or ``None`` when the
    inputs do not form one. Idempotent: relinking the same identifier to the same
    parcel refreshes it, and relinking to a *different* parcel repoints it, which
    is the correct behaviour when a customer corrects a record's address.
    """
    key = external_record_key(source_system=source_system, external_id=external_id)
    if key is None or not parcel_key:
        return None
    session = await get_session()
    try:
        existing = (
            await session.execute(
                select(ExternalRecord).where(
                    ExternalRecord.workspace_id == current_tenant_id(),
                    ExternalRecord.external_key == key,
                )
            )
        ).scalar_one_or_none()
        if existing is not None:
            existing.parcel_key = parcel_key
            existing.source_address = (source_address or existing.source_address or "")[
                :500
            ] or None
            existing.updated_at = datetime.now(timezone.utc)
        else:
            session.add(
                ExternalRecord(
                    workspace_id=current_tenant_id(),
                    external_key=key,
                    source_system=source_system.strip()[:100],
                    external_id=external_id.strip()[:200],
                    parcel_key=parcel_key,
                    source_address=(source_address or "")[:500] or None,
                )
            )
        await session.commit()
        return key
    finally:
        await session.close()


async def lookup_external_record(*, source_system: str, external_id: str) -> str | None:
    """The parcel a customer system's identifier points at, or ``None``."""
    key = external_record_key(source_system=source_system, external_id=external_id)
    if key is None:
        return None
    session = await get_session()
    try:
        result = await session.execute(
            select(ExternalRecord.parcel_key).where(
                ExternalRecord.workspace_id == current_tenant_id(),
                ExternalRecord.external_key == key,
            )
        )
        return result.scalar_one_or_none()
    finally:
        await session.close()


async def external_records_for_parcel(parcel_key: str) -> list[dict[str, str]]:
    """Every customer identifier pointing at this parcel.

    The reverse direction, which a webhook needs: a run finishes against
    ``ca:sandiego:1461216100`` and the delivery has to name the customer's own
    record ids, not ours. Several systems (and several records within one) may
    legitimately point at one parcel, so this returns a list.
    """
    if not parcel_key:
        return []
    session = await get_session()
    try:
        rows = (
            await session.execute(
                select(
                    ExternalRecord.source_system,
                    ExternalRecord.external_id,
                    ExternalRecord.external_key,
                ).where(
                    ExternalRecord.workspace_id == current_tenant_id(),
                    ExternalRecord.parcel_key == parcel_key,
                )
            )
        ).all()
        return [
            {"source_system": r.source_system, "external_id": r.external_id, "key": r.external_key}
            for r in rows
        ]
    finally:
        await session.close()
