"""A machine can now authenticate — and only as narrowly as it was granted.

``ServicePrincipal``, ``issue_service_principal_token`` and
``verify_service_principal_token`` were fully built and covered by tests, yet
neither issuance nor verification was called from any route or middleware. The
credential type existed and was unreachable: every authenticated route went
through ``get_current_user`` -> the Clerk verifier, so the only way into PlotLot
was a person with a browser session.

These tests pin the wiring and, more importantly, the boundaries on it — the
places where a machine credential must NOT be able to go.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from http import HTTPMethod
from unittest.mock import AsyncMock, patch

import jwt
import pytest

from plotlot.api.auth import _service_principal_actor, actor_is_service_principal
from plotlot.api.auth_types import Actor, Capability, IdentityRole, capabilities_for_role
from plotlot.api.route_policy import capability_for_route
from plotlot.api.service_auth import issue_service_principal_token
from plotlot.api.service_principals import GRANTABLE_ACTIONS
from plotlot.config import settings
from plotlot.security.service_principal_store import PrincipalRecord

TENANT = "tenant-a"


@pytest.fixture(autouse=True)
def _signing_key(monkeypatch):
    """A deterministic key. Long enough to satisfy the deployment-readiness check."""
    monkeypatch.setattr(settings, "service_principal_signing_key", "k" * 48)
    return settings.service_principal_signing_key


def _token(
    *,
    actions: frozenset[str] = frozenset({Capability.RUN_ANALYSIS.value}),
    tenant_id: str = TENANT,
    principal_id: str = "sp_abc123",
    ttl: int | None = None,
) -> str:
    return issue_service_principal_token(
        principal_id=principal_id,
        tenant_id=tenant_id,
        actions=actions,
        ttl_seconds=ttl or settings.service_principal_max_ttl_seconds,
    )


def _record(
    *,
    actions: tuple[str, ...] = (Capability.RUN_ANALYSIS.value,),
    revoked: bool = False,
    expired: bool = False,
) -> PrincipalRecord:
    now = datetime.now(UTC)
    return PrincipalRecord(
        principal_id="sp_abc123",
        tenant_id=TENANT,
        name="customer-crm",
        allowed_actions=actions,
        expires_at=now - timedelta(days=1) if expired else now + timedelta(days=30),
        revoked_at=now if revoked else None,
        created_at=now,
        last_used_at=None,
        has_secret=True,
    )


# --------------------------------------------------------------------------
# The token becomes an identity
# --------------------------------------------------------------------------


class TestTokenToActor:
    def test_a_valid_token_produces_an_actor(self):
        actor = _service_principal_actor(_token())
        assert actor is not None
        assert actor.tenant_id == TENANT
        assert actor.user_id == "sp_abc123"
        assert actor.capabilities == frozenset({Capability.RUN_ANALYSIS})

    def test_capabilities_come_from_the_token_not_from_a_role(self):
        """A role is a bundle chosen for a person. A service principal exists to
        hold a narrower set than any role offers, and widening it to the nearest
        role would grant an integration permissions nobody asked for."""
        actor = _service_principal_actor(
            _token(actions=frozenset({Capability.RELEASE_EXTERNAL.value}))
        )
        assert actor is not None
        assert actor.capabilities == frozenset({Capability.RELEASE_EXTERNAL})
        # The token grants something the assigned role does NOT carry, proving
        # the role is never consulted to widen or to bound the capability set.
        assert Capability.RELEASE_EXTERNAL not in capabilities_for_role(actor.role)
        assert actor.capabilities != capabilities_for_role(actor.role)

    def test_it_is_identifiable_as_a_machine(self):
        actor = _service_principal_actor(_token())
        assert actor is not None
        assert actor_is_service_principal(actor) is True

    def test_a_human_actor_is_not_mistaken_for_a_machine(self):
        human = Actor(
            user_id="user_abc",
            tenant_id=TENANT,
            role=IdentityRole.ADMIN,
            capabilities=capabilities_for_role(IdentityRole.ADMIN),
        )
        assert actor_is_service_principal(human) is False

    def test_an_unknown_action_grants_nothing_but_does_not_invalidate(self):
        """Adding a capability to the enum later must not retroactively break
        tokens already in the wild."""
        actor = _service_principal_actor(
            _token(actions=frozenset({Capability.RUN_ANALYSIS.value, "some:future-action"}))
        )
        assert actor is not None
        assert actor.capabilities == frozenset({Capability.RUN_ANALYSIS})


class TestTokensThatMustBeRejected:
    def test_a_clerk_session_token_is_not_treated_as_a_service_principal(self):
        """The two credential kinds share one header. A session token must fall
        through to the Clerk verifier, never be adopted as a machine identity."""
        clerk_shaped = jwt.encode({"sub": "user_1", "tenant_id": TENANT}, "other-key")
        assert _service_principal_actor(clerk_shaped) is None

    def test_a_token_signed_with_the_wrong_key_is_rejected(self):
        forged = jwt.encode(
            {
                "sub": "sp_evil",
                "iss": settings.service_principal_issuer,
                "aud": settings.service_principal_audience,
                "iat": int(datetime.now(UTC).timestamp()),
                "nbf": int(datetime.now(UTC).timestamp()),
                "exp": int((datetime.now(UTC) + timedelta(minutes=10)).timestamp()),
                "jti": "j1",
                "tenant_id": TENANT,
                "actions": [Capability.RUN_ANALYSIS.value],
                "token_type": "service_principal",
            },
            "not-the-signing-key",
        )
        assert _service_principal_actor(forged) is None

    def test_a_tampered_tenant_is_rejected(self):
        """The tenant is adopted from the token, so the signature is what makes
        that safe. Editing the claim must invalidate the token."""
        token = _token()
        header, payload, signature = token.split(".")
        tampered = jwt.encode(
            {**jwt.decode(token, options={"verify_signature": False}), "tenant_id": "tenant-b"},
            "wrong-key",
        )
        assert _service_principal_actor(tampered) is None
        assert signature and header and payload  # the original was well-formed

    def test_an_expired_token_is_rejected(self):
        expired = jwt.encode(
            {
                "sub": "sp_abc123",
                "iss": settings.service_principal_issuer,
                "aud": settings.service_principal_audience,
                "iat": int((datetime.now(UTC) - timedelta(hours=2)).timestamp()),
                "nbf": int((datetime.now(UTC) - timedelta(hours=2)).timestamp()),
                "exp": int((datetime.now(UTC) - timedelta(hours=1)).timestamp()),
                "jti": "j1",
                "tenant_id": TENANT,
                "actions": [Capability.RUN_ANALYSIS.value],
                "token_type": "service_principal",
            },
            settings.service_principal_signing_key,
        )
        assert _service_principal_actor(expired) is None

    def test_a_token_with_no_recognised_action_yields_no_identity(self):
        """Authenticating with zero capabilities would pass auth and then fail
        every route with a confusing 403."""
        assert _service_principal_actor(_token(actions=frozenset({"nonsense:action"}))) is None

    def test_garbage_is_rejected_without_raising(self):
        for value in ("", "not-a-jwt", "a.b.c"):
            assert _service_principal_actor(value) is None


# --------------------------------------------------------------------------
# What a machine credential may never reach
# --------------------------------------------------------------------------


class TestGrantBoundaries:
    @pytest.mark.parametrize(
        "capability",
        [
            Capability.MANAGE_SERVICE_PRINCIPALS,
            Capability.ADMINISTER_SYSTEM,
            Capability.PERFORM_DESTRUCTIVE_ACTION,
            Capability.MANAGE_WORKSPACE,
            Capability.MANAGE_MEMBERS,
            Capability.MANAGE_CONNECTORS,
            Capability.USE_DEBUG_TOOLS,
        ],
    )
    def test_administrative_capabilities_are_not_grantable(self, capability):
        """A machine credential must never mint another machine credential,
        administer the system, or perform a destructive action."""
        assert capability.value not in GRANTABLE_ACTIONS

    def test_the_grantable_set_is_exactly_the_analysis_capabilities(self):
        assert GRANTABLE_ACTIONS == frozenset(
            {
                Capability.RUN_ANALYSIS.value,
                Capability.VIEW_ANALYSIS.value,
                Capability.REVIEW_ANALYSIS.value,
                Capability.RELEASE_EXTERNAL.value,
            }
        )

    def test_every_grantable_action_is_a_real_capability(self):
        """A typo here would create an action that can be granted and can never
        satisfy any route."""
        for action in GRANTABLE_ACTIONS:
            assert Capability(action)


# --------------------------------------------------------------------------
# Route policy
# --------------------------------------------------------------------------


class TestRoutePolicy:
    def test_the_token_exchange_is_unauthenticated(self):
        """It has no prior actor: the credential in the body IS the identity."""
        assert capability_for_route(HTTPMethod.POST, "/api/v1/service-principals/token") is None

    @pytest.mark.parametrize(
        ("method", "path"),
        [
            (HTTPMethod.POST, "/api/v1/service-principals"),
            (HTTPMethod.GET, "/api/v1/service-principals"),
            (HTTPMethod.POST, "/api/v1/service-principals/sp_1/rotate"),
            (HTTPMethod.DELETE, "/api/v1/service-principals/sp_1"),
        ],
    )
    def test_management_requires_the_administrative_capability(self, method, path):
        """Without an explicit rule the fall-through maps POST to RUN_ANALYSIS
        and GET to VIEW_ANALYSIS — letting an ANALYST mint a machine credential
        and any viewer enumerate them."""
        assert capability_for_route(method, path) == Capability.MANAGE_SERVICE_PRINCIPALS

    def test_an_analyst_cannot_manage_service_principals(self):
        analyst = capabilities_for_role(IdentityRole.ANALYST)
        assert Capability.MANAGE_SERVICE_PRINCIPALS not in analyst

    @pytest.mark.parametrize("role", [IdentityRole.OWNER, IdentityRole.ADMIN])
    def test_administrators_can(self, role):
        assert Capability.MANAGE_SERVICE_PRINCIPALS in capabilities_for_role(role)


# --------------------------------------------------------------------------
# Revocation takes effect now, not at expiry
# --------------------------------------------------------------------------


class TestMiddlewareResolution:
    """A token stays cryptographically valid for up to 15 minutes after the
    principal behind it is revoked. A live registry lookup on every request is
    what makes revocation immediate."""

    async def _authorize(self, actor: Actor, principal, capability=Capability.RUN_ANALYSIS):
        from plotlot.api import security_middleware as mw

        async def call_next(_request):
            return "PASSED"

        request = type(
            "R",
            (),
            {
                "method": "GET",
                "url": type("U", (), {"path": "/api/v1/analyses"})(),
                "headers": {},
                "query_params": type("Q", (), {"getlist": lambda self, _k: []})(),
                "state": type("S", (), {})(),
            },
        )()
        with (
            patch.object(mw, "get_current_user", AsyncMock(return_value=actor.as_request_user())),
            patch.object(mw, "capability_for_route", lambda *a, **k: capability),
            patch.object(mw, "resolve_active_principal", AsyncMock(return_value=principal)),
            patch.object(mw.settings, "auth_enabled", True),
        ):
            return await mw.authorize_request(request, call_next)

    @pytest.mark.asyncio
    async def test_an_active_principal_is_allowed_through(self):
        actor = _service_principal_actor(_token())
        assert actor is not None
        assert await self._authorize(actor, _record()) == "PASSED"

    @pytest.mark.asyncio
    @pytest.mark.parametrize("kwargs", [{"revoked": True}, {"expired": True}])
    async def test_a_revoked_or_expired_principal_is_refused(self, kwargs):
        """`resolve_active_principal` returns None for both, and the middleware
        must refuse rather than fall through on a still-valid signature."""
        actor = _service_principal_actor(_token())
        assert actor is not None
        response = await self._authorize(actor, None)
        assert response != "PASSED"
        assert response.status_code == 403

    @pytest.mark.asyncio
    async def test_capabilities_are_intersected_with_the_live_registry(self):
        """Narrowing a principal's actions must take effect immediately, even
        while an older and broader token is still within its 15 minutes."""
        actor = _service_principal_actor(
            _token(
                actions=frozenset({Capability.RUN_ANALYSIS.value, Capability.VIEW_ANALYSIS.value})
            )
        )
        assert actor is not None
        narrowed = _record(actions=(Capability.VIEW_ANALYSIS.value,))
        response = await self._authorize(actor, narrowed, capability=Capability.RUN_ANALYSIS)
        assert response != "PASSED"
        assert response.status_code == 403

    @pytest.mark.asyncio
    async def test_a_token_is_never_widened_by_the_registry(self):
        """The reverse direction: the registry may since have been widened, and
        honouring that would silently upgrade a narrowly-issued token."""
        actor = _service_principal_actor(
            _token(actions=frozenset({Capability.VIEW_ANALYSIS.value}))
        )
        assert actor is not None
        widened = _record(actions=(Capability.RUN_ANALYSIS.value, Capability.VIEW_ANALYSIS.value))
        response = await self._authorize(actor, widened, capability=Capability.RUN_ANALYSIS)
        assert response != "PASSED"
        assert response.status_code == 403
