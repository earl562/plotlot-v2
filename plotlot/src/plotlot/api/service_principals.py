"""Service-principal management and the token exchange.

This is the front door for a machine. Everything else in the API authenticates a
person holding a Clerk session; a customer's backend has no browser and no
session, and until this router existed it had no way in at all — the credential
type was fully built and simply unreachable from any route.

**Two audiences, two auth models, in one router.**

*Management* (create / list / rotate / revoke) is done by a human administrator
through the ordinary Clerk path, gated on ``MANAGE_SERVICE_PRINCIPALS``. Issuing
a machine credential is an administrative act and should require a person.

*Exchange* (``POST /token``) is the one endpoint a machine calls with no prior
identity, because the credential it presents is what establishes identity. It is
exempt from the capability gate for the same reason the Stripe webhook is: there
is no actor yet to check a capability against.

**The two lifetimes are deliberately different.** The client secret lives a year
by default; the token it buys lives at most fifteen minutes. Long enough to store
in a deployment, short enough that the thing on the wire is never worth stealing.
"""

from __future__ import annotations

import logging

from fastapi import APIRouter, HTTPException, Request, status
from pydantic import BaseModel, Field

from plotlot.api.auth_types import Actor, Capability
from plotlot.api.service_auth import (
    ServicePrincipalConfigurationError,
    issue_service_principal_token,
)
from plotlot.config import settings
from plotlot.security.service_principal_store import (
    DEFAULT_PRINCIPAL_TTL_DAYS,
    PrincipalRecord,
    authenticate_secret,
    create_service_principal,
    list_service_principals,
    revoke_service_principal,
    rotate_secret,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/service-principals", tags=["service-principals"])

#: Capabilities a service principal may be granted. Deliberately a subset:
#: a machine credential must never be able to mint another machine credential,
#: administer the system, or perform a destructive action. Those require a person.
GRANTABLE_ACTIONS: frozenset[str] = frozenset(
    {
        Capability.RUN_ANALYSIS.value,
        Capability.VIEW_ANALYSIS.value,
        Capability.REVIEW_ANALYSIS.value,
        Capability.RELEASE_EXTERNAL.value,
    }
)


class CreatePrincipalRequest(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    allowed_actions: list[str] = Field(min_length=1)
    ttl_days: int = Field(default=DEFAULT_PRINCIPAL_TTL_DAYS, ge=1, le=3650)


class PrincipalResponse(BaseModel):
    """A principal as it can safely be shown. Never carries a secret."""

    principal_id: str
    name: str
    allowed_actions: list[str]
    expires_at: str
    revoked_at: str | None
    created_at: str | None
    last_used_at: str | None
    has_secret: bool
    is_active: bool


class IssuedSecretResponse(BaseModel):
    """The one and only time a secret is visible."""

    principal_id: str
    secret: str
    expires_at: str
    warning: str = (
        "Store this secret now. It is hashed at rest and cannot be shown again; "
        "if it is lost, rotate the principal to issue a new one."
    )


class TokenRequest(BaseModel):
    principal_id: str = Field(min_length=1, max_length=120)
    secret: str = Field(min_length=1, max_length=512)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "Bearer"
    expires_in: int
    granted_actions: list[str]


def _actor(request: Request) -> tuple[Actor, str]:
    """The verified caller and their tenant, both guaranteed present.

    Returns the tenant separately rather than leaving it on the actor because
    `Actor.tenant_id` is `str | None` for identities that have not joined a
    workspace. Handing back the narrowed value keeps every caller below from
    re-checking it, and keeps the type checker honest about the fact that it was
    checked exactly once, here.
    """
    actor = getattr(request.state, "actor", None)
    if not isinstance(actor, Actor) or actor.tenant_id is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Tenant membership required"
        )
    return actor, actor.tenant_id


def _as_response(record: PrincipalRecord) -> PrincipalResponse:
    return PrincipalResponse(
        principal_id=record.principal_id,
        name=record.name,
        allowed_actions=list(record.allowed_actions),
        expires_at=record.expires_at.isoformat(),
        revoked_at=record.revoked_at.isoformat() if record.revoked_at else None,
        created_at=record.created_at.isoformat() if record.created_at else None,
        last_used_at=record.last_used_at.isoformat() if record.last_used_at else None,
        has_secret=record.has_secret,
        is_active=record.is_active,
    )


@router.post("", response_model=IssuedSecretResponse, status_code=status.HTTP_201_CREATED)
async def create_principal(body: CreatePrincipalRequest, request: Request):
    """Create a machine identity and issue its secret.

    The secret is in this response and nowhere else, ever.
    """
    actor, tenant_id = _actor(request)
    requested = frozenset(body.allowed_actions)
    ungrantable = requested - GRANTABLE_ACTIONS
    if ungrantable:
        # Named explicitly: a silent narrowing would hand back a credential that
        # looks like what was asked for and quietly does less.
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail={
                "message": "These actions cannot be granted to a machine identity",
                "ungrantable": sorted(ungrantable),
                "grantable": sorted(GRANTABLE_ACTIONS),
            },
        )
    # A principal cannot exceed the person creating it. Otherwise the weakest
    # admin account becomes a ladder to capabilities it does not itself hold.
    beyond_creator = {a for a in requested if Capability(a) not in actor.capabilities}
    if beyond_creator:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "message": "Cannot grant actions you do not hold",
                "actions": sorted(beyond_creator),
            },
        )

    _record, issued = await create_service_principal(
        tenant_id=tenant_id,
        name=body.name,
        allowed_actions=requested,
        created_by_user_id=actor.user_id,
        ttl_days=body.ttl_days,
    )
    logger.info(
        "Service principal %s created for tenant %s by %s",
        issued.principal_id,
        tenant_id,
        actor.user_id,
    )
    return IssuedSecretResponse(
        principal_id=issued.principal_id,
        secret=issued.secret,
        expires_at=issued.expires_at.isoformat(),
    )


@router.get("", response_model=list[PrincipalResponse])
async def list_principals(request: Request):
    """Every machine identity for the caller's tenant. No secrets."""
    _actor_, tenant_id = _actor(request)
    return [_as_response(r) for r in await list_service_principals(tenant_id=tenant_id)]


@router.post("/{principal_id}/rotate", response_model=IssuedSecretResponse)
async def rotate_principal_secret(principal_id: str, request: Request):
    """Issue a new secret and invalidate the old one immediately."""
    actor, tenant_id = _actor(request)
    issued = await rotate_secret(tenant_id=tenant_id, principal_id=principal_id)
    if issued is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Service principal not found"
        )
    logger.info("Service principal %s rotated by %s", principal_id, actor.user_id)
    return IssuedSecretResponse(
        principal_id=issued.principal_id,
        secret=issued.secret,
        expires_at=issued.expires_at.isoformat(),
    )


@router.delete("/{principal_id}")
async def revoke_principal(principal_id: str, request: Request):
    """Revoke immediately. Live tokens stop working on their next request."""
    actor, tenant_id = _actor(request)
    if not await revoke_service_principal(tenant_id=tenant_id, principal_id=principal_id):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Service principal not found"
        )
    logger.info("Service principal %s revoked by %s", principal_id, actor.user_id)
    return {"principal_id": principal_id, "revoked": True}


@router.post("/token", response_model=TokenResponse)
async def exchange_secret_for_token(body: TokenRequest):
    """Exchange a client secret for a short-lived bearer token.

    The only unauthenticated endpoint in this router, necessarily: the credential
    presented here is what establishes identity, so there is no prior actor to
    gate on.

    Every failure returns the same 401 with the same wording. Distinguishing
    "unknown principal" from "wrong secret" from "revoked" lets a caller
    enumerate which principal ids exist and learn whether a secret they hold was
    ever valid.
    """
    if not settings.service_principal_signing_key:
        # A misconfigured deployment must refuse rather than fall back to some
        # weaker identity. Distinct from 401: this is our fault, not the caller's.
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Service-principal authentication is not configured on this deployment",
        )

    record = await authenticate_secret(principal_id=body.principal_id, secret=body.secret)
    if record is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid service-principal credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )

    granted = frozenset(record.allowed_actions) & GRANTABLE_ACTIONS
    if not granted:
        # The principal exists and authenticated, but every action it holds has
        # since been removed from the grantable set. A token with no capabilities
        # would authenticate and then fail every route with a confusing 403.
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This service principal holds no currently grantable actions",
        )

    ttl = settings.service_principal_max_ttl_seconds
    try:
        token = issue_service_principal_token(
            principal_id=record.principal_id,
            tenant_id=record.tenant_id,
            actions=granted,
            ttl_seconds=ttl,
        )
    except ServicePrincipalConfigurationError as exc:
        logger.error("Service-principal token issuance failed: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Service-principal authentication is misconfigured on this deployment",
        ) from exc

    return TokenResponse(
        access_token=token,
        expires_in=ttl,
        granted_actions=sorted(granted),
    )
