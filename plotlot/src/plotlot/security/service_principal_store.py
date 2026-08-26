"""Issuing, authenticating and revoking service-principal credentials.

**Why a secret and not just a token.** Service-principal JWTs are capped at 15
minutes (``service_principal_max_ttl_seconds``, max 900). That cap is the point —
a credential that travels on every request should always be near expiry and
narrowly scoped. It also means a JWT cannot be the thing a customer stores:
nobody redeploys an integration every quarter hour. So the long-lived half is a
client secret held by the customer, exchanged for a short-lived token.

**What is stored.** Only a salted scrypt hash, with a per-principal salt that is
never reused across rotations. The secret is returned exactly once, at creation
or rotation. A store that can print a customer's credential back to whoever reads
the database is a breach waiting for an audience.

**Why scrypt rather than SHA-256.** The common argument for a fast hash on API
keys is that the secret is high-entropy, so brute force is infeasible regardless
— and that is true here (256 bits from ``secrets.token_urlsafe``). The reason to
use a slow KDF anyway is that it costs nothing where it is actually spent: the
per-request path is JWT verification, and the secret is touched only on the
exchange, which a well-behaved client performs at most four times an hour. Paying
for memory-hardness on a rare call is free insurance against the day someone
issues a short secret by hand.

**Every function here is tenant-scoped.** An identity store is precisely where a
missing tenant predicate hands one customer another's integration, and the
row-level security that would otherwise catch it is still inert in production
(``neondb_owner`` holds ``BYPASSRLS``).
"""

from __future__ import annotations

import hashlib
import hmac
import logging
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import cast

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from plotlot.storage.db import get_session
from plotlot.storage.models import ServicePrincipal

logger = logging.getLogger(__name__)

#: scrypt parameters. n=2**14 keeps the exchange well under a human-perceptible
#: pause while remaining costly in bulk; r and p are the customary pairing.
_SCRYPT_N = 2**14
_SCRYPT_R = 8
_SCRYPT_P = 1
_SCRYPT_DKLEN = 32

#: 32 bytes -> 256 bits of entropy in the issued secret.
_SECRET_BYTES = 32
_SALT_BYTES = 16

#: Prefix on the visible secret. Costs nothing and makes a leaked credential
#: identifiable in a log or a paste — the property that lets a scanner revoke it
#: before it is used.
SECRET_PREFIX = "plsp_"

#: Default lifetime of the credential itself, distinct from the 15-minute token.
DEFAULT_PRINCIPAL_TTL_DAYS = 365


@dataclass(frozen=True, slots=True)
class IssuedSecret:
    """A newly minted credential. ``secret`` is visible here and nowhere else."""

    principal_id: str
    secret: str
    expires_at: datetime


@dataclass(frozen=True, slots=True)
class PrincipalRecord:
    """A service principal as it can safely be shown back to a customer."""

    principal_id: str
    tenant_id: str
    name: str
    allowed_actions: tuple[str, ...]
    expires_at: datetime
    revoked_at: datetime | None
    created_at: datetime | None
    last_used_at: datetime | None
    has_secret: bool

    @property
    def is_active(self) -> bool:
        if self.revoked_at is not None:
            return False
        return self.expires_at > datetime.now(UTC)


def _hash_secret(secret: str, salt_hex: str) -> str:
    return hashlib.scrypt(
        secret.encode("utf-8"),
        salt=bytes.fromhex(salt_hex),
        n=_SCRYPT_N,
        r=_SCRYPT_R,
        p=_SCRYPT_P,
        dklen=_SCRYPT_DKLEN,
    ).hex()


def _generate_secret() -> str:
    return f"{SECRET_PREFIX}{secrets.token_urlsafe(_SECRET_BYTES)}"


def _as_record(row: ServicePrincipal) -> PrincipalRecord:
    return PrincipalRecord(
        principal_id=str(row.id),
        tenant_id=str(row.workspace_id),
        name=str(row.name),
        allowed_actions=tuple(row.allowed_actions or ()),
        expires_at=row.expires_at,
        revoked_at=row.revoked_at,
        created_at=row.created_at,
        last_used_at=row.last_used_at,
        has_secret=bool(row.secret_hash),
    )


async def create_service_principal(
    *,
    tenant_id: str,
    name: str,
    allowed_actions: frozenset[str],
    created_by_user_id: str,
    ttl_days: int = DEFAULT_PRINCIPAL_TTL_DAYS,
) -> tuple[PrincipalRecord, IssuedSecret]:
    """Create a principal and issue its one and only visible secret."""
    if not tenant_id or not name or not allowed_actions:
        raise ValueError("tenant, name, and at least one allowed action are required")
    if not 0 < ttl_days <= 3650:
        raise ValueError("service-principal lifetime must be between 1 and 3650 days")

    principal_id = f"sp_{secrets.token_urlsafe(16)}"
    secret = _generate_secret()
    salt_hex = secrets.token_bytes(_SALT_BYTES).hex()
    expires_at = datetime.now(UTC) + timedelta(days=ttl_days)

    session = await get_session()
    try:
        session.add(
            ServicePrincipal(
                id=principal_id,
                workspace_id=tenant_id,
                name=name[:200],
                allowed_actions=sorted(allowed_actions),
                expires_at=expires_at,
                created_by_user_id=created_by_user_id,
                secret_hash=_hash_secret(secret, salt_hex),
                secret_salt=salt_hex,
            )
        )
        await session.commit()
        row = await session.get(ServicePrincipal, principal_id)
    finally:
        await session.close()

    if row is None:  # pragma: no cover - the row was just committed
        raise RuntimeError("service principal disappeared immediately after creation")
    return _as_record(row), IssuedSecret(
        principal_id=principal_id, secret=secret, expires_at=expires_at
    )


async def rotate_secret(*, tenant_id: str, principal_id: str) -> IssuedSecret | None:
    """Replace the secret, invalidating the old one immediately.

    A new salt is generated with it. Reusing the salt across rotations would let
    anyone holding both hashes confirm whether the secret actually changed.
    """
    secret = _generate_secret()
    salt_hex = secrets.token_bytes(_SALT_BYTES).hex()

    session = await get_session()
    try:
        row = await _load(session, tenant_id=tenant_id, principal_id=principal_id)
        if row is None:
            return None
        row.secret_hash = _hash_secret(secret, salt_hex)
        row.secret_salt = salt_hex
        await session.commit()
        expires_at = row.expires_at
    finally:
        await session.close()

    return IssuedSecret(principal_id=principal_id, secret=secret, expires_at=expires_at)


async def revoke_service_principal(*, tenant_id: str, principal_id: str) -> bool:
    """Mark the principal revoked. Idempotent; the first revocation timestamp wins."""
    session = await get_session()
    try:
        row = await _load(session, tenant_id=tenant_id, principal_id=principal_id)
        if row is None:
            return False
        if row.revoked_at is None:
            row.revoked_at = datetime.now(UTC)
            await session.commit()
        return True
    finally:
        await session.close()


async def list_service_principals(*, tenant_id: str) -> list[PrincipalRecord]:
    """Every principal for one tenant. Never includes secrets or their hashes."""
    session = await get_session()
    try:
        rows = (
            await session.execute(
                select(ServicePrincipal)
                .where(ServicePrincipal.workspace_id == tenant_id)
                .order_by(ServicePrincipal.created_at.desc())
            )
        ).scalars()
        return [_as_record(row) for row in rows]
    finally:
        await session.close()


async def authenticate_secret(*, principal_id: str, secret: str) -> PrincipalRecord | None:
    """Verify a presented secret. ``None`` for every failure, without saying which.

    Unknown principal, wrong secret, revoked, expired and never-issued all return
    the same answer. Distinguishing them would let a caller enumerate which
    principal ids exist, and "revoked" versus "wrong secret" tells an attacker
    whether the secret they hold was ever valid.

    Not tenant-scoped, and deliberately so: this is the one entry point where the
    caller has no established tenant yet — the credential is what establishes it.
    The principal id is unguessable (128 bits) and the tenant is read from the
    row, never from the request.
    """
    if not principal_id or not secret:
        return None

    session = await get_session()
    try:
        row = await session.get(ServicePrincipal, principal_id)
        if row is None or not row.secret_hash or not row.secret_salt:
            # Still burn a hash so a missing principal and a wrong secret take
            # comparable time; the id space is unguessable, but a timing oracle
            # on existence is free to close.
            _hash_secret(secret, secrets.token_bytes(_SALT_BYTES).hex())
            return None

        candidate = _hash_secret(secret, str(row.secret_salt))
        if not hmac.compare_digest(candidate, str(row.secret_hash)):
            return None

        record = _as_record(row)
        if not record.is_active:
            return None

        row.last_used_at = datetime.now(UTC)
        await session.commit()
        return record
    finally:
        await session.close()


async def resolve_active_principal(*, tenant_id: str, principal_id: str) -> PrincipalRecord | None:
    """The per-request check behind a presented TOKEN.

    A short-lived token stays valid for up to 15 minutes after the principal
    behind it is revoked unless something re-checks, so the middleware calls this
    on every service-principal request. That is the whole value of a 15-minute
    cap being paired with a live lookup: revocation takes effect now, not at
    expiry.
    """
    session = await get_session()
    try:
        row = await _load(session, tenant_id=tenant_id, principal_id=principal_id)
        if row is None:
            return None
        record = _as_record(row)
        return record if record.is_active else None
    finally:
        await session.close()


async def _load(
    session: AsyncSession, *, tenant_id: str, principal_id: str
) -> ServicePrincipal | None:
    """Tenant-scoped fetch. The predicate is in the query, not in an assumption."""
    row = (
        await session.execute(
            select(ServicePrincipal).where(
                ServicePrincipal.id == principal_id,
                ServicePrincipal.workspace_id == tenant_id,
            )
        )
    ).scalar_one_or_none()
    return cast(ServicePrincipal | None, row)
