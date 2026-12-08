"""Production Clerk JWT verification and request actor derivation."""

from __future__ import annotations

from collections.abc import Callable
from functools import lru_cache
from hashlib import sha256
from typing import Literal, TypedDict

import httpx
import jwt
from fastapi import HTTPException, Request, status
from jwt.algorithms import RSAAlgorithm
from pydantic import BaseModel, ConfigDict, Field, JsonValue, TypeAdapter, ValidationError

from plotlot.api.auth_types import (
    Actor,
    Capability,
    IdentityRole,
    ServicePrincipalClaims,
    ServicePrincipalScope,
    capabilities_for_role,
)
from plotlot.api.service_auth import (
    issue_service_principal_token,
    verify_service_principal_token,
)
from plotlot.config import settings


class _JWKS(TypedDict):
    keys: list[dict[str, JsonValue]]


class _VerificationKey(BaseModel):
    """Only public RSA material is retained; provider metadata is not key material."""

    model_config = ConfigDict(frozen=True, strict=True, extra="ignore")
    kid: str = Field(min_length=1)
    kty: Literal["RSA"]
    alg: Literal["RS256"] = "RS256"
    use: Literal["sig"] = "sig"
    key_ops: list[Literal["verify"]] = Field(default=["verify"], min_length=1, max_length=1)
    n: str = Field(min_length=1, pattern=r"^[A-Za-z0-9_-]+$")
    e: str = Field(min_length=1, pattern=r"^[A-Za-z0-9_-]+$")


class _ClerkClaims(BaseModel):
    model_config = ConfigDict(frozen=True)

    sub: str
    azp: str
    jti: str
    org_id: str | None = None
    org_role: str | None = None
    email: str | None = None


JWKSFetcher = Callable[[str], _JWKS]


def _fetch_remote_jwks(url: str) -> _JWKS:
    timeout = httpx.Timeout(connect=3.0, read=5.0, write=5.0, pool=3.0)
    limits = httpx.Limits(
        max_connections=4,
        max_keepalive_connections=2,
        keepalive_expiry=30.0,
    )
    transport = httpx.HTTPTransport(retries=2)
    with httpx.Client(
        timeout=timeout,
        limits=limits,
        transport=transport,
        follow_redirects=False,
        trust_env=False,
    ) as client:
        try:
            with client.stream("GET", url, headers={"Accept": "application/json"}) as response:
                response.raise_for_status()
                content = bytearray()
                for chunk in response.iter_bytes(chunk_size=16_384):
                    if len(content) + len(chunk) > 1_048_576:
                        raise jwt.InvalidTokenError("JWKS response exceeds the size limit")
                    content.extend(chunk)
                return TypeAdapter(_JWKS).validate_json(content)
        except (httpx.HTTPError, ValidationError) as exc:
            raise jwt.InvalidTokenError("Signing keys unavailable or invalid") from exc


def _identity_role(raw_role: str | None) -> IdentityRole:
    normalized = (raw_role or "").removeprefix("org:")
    try:
        return IdentityRole(normalized)
    except ValueError:
        return IdentityRole.VIEWER


class ClerkJWTVerifier:
    """Verify Clerk session JWTs against a pinned, rotating JWKS endpoint."""

    def __init__(
        self,
        *,
        jwks_url: str,
        issuer: str,
        audience: str,
        authorized_parties: frozenset[str],
        revoked_token_ids: frozenset[str],
        fetch_jwks: JWKSFetcher = _fetch_remote_jwks,
    ) -> None:
        self._jwks_url = jwks_url
        self._issuer = issuer
        self._audience = audience
        self._authorized_parties = authorized_parties
        self._revoked_token_ids = revoked_token_ids
        self._fetch_jwks = fetch_jwks
        self._keys: dict[str, _VerificationKey] = {}

    def _refresh_keys(self) -> None:
        if not self._jwks_url:
            raise jwt.InvalidTokenError("JWT verifier is not configured")
        jwks = self._fetch_jwks(self._jwks_url)
        keys: dict[str, _VerificationKey] = {}
        seen: set[str] = set()
        for candidate in jwks["keys"]:
            kid = candidate.get("kid")
            if not isinstance(kid, str) or not kid:
                continue
            if kid in seen:
                raise jwt.InvalidTokenError("Ambiguous JWT signing key")
            seen.add(kid)
            if {"d", "p", "q", "dp", "dq", "qi", "oth"}.intersection(candidate):
                continue
            try:
                keys[kid] = _VerificationKey.model_validate(candidate)
            except ValidationError:
                continue  # A mixed JWKS can also serve unrelated algorithms or encryption.
        self._keys = keys

    def _key_for_token(self, token: str):
        header = jwt.get_unverified_header(token)
        if header.get("alg") != "RS256":
            raise jwt.InvalidTokenError("JWT algorithm is not permitted")
        kid = header.get("kid")
        if not isinstance(kid, str) or not kid:
            raise jwt.InvalidTokenError("JWT signing key id is missing")
        jwk = self._keys.get(kid)
        if jwk is None:
            self._refresh_keys()
            jwk = self._keys.get(kid)
        if jwk is None:
            raise jwt.InvalidTokenError("JWT signing key is unknown")
        try:
            key = RSAAlgorithm.from_jwk({"kty": "RSA", "n": jwk.n, "e": jwk.e})
            if key.key_size < 2048:
                raise jwt.InvalidTokenError("JWT signing key below minimum size")
            return key
        except (jwt.InvalidKeyError, ValueError, TypeError, OverflowError) as exc:
            raise jwt.InvalidTokenError("Invalid JWT signing key") from exc

    def verify(self, token: str) -> Actor:
        key = self._key_for_token(token)
        try:
            payload = jwt.decode(
                token,
                key,
                algorithms=["RS256"],
                issuer=self._issuer,
                audience=self._audience,
                options={
                    "require": [
                        "sub",
                        "iss",
                        "aud",
                        "azp",
                        "iat",
                        "nbf",
                        "exp",
                        "jti",
                    ]
                },
            )
        except jwt.ExpiredSignatureError as exc:
            raise jwt.InvalidTokenError("JWT expired") from exc
        except jwt.InvalidAudienceError as exc:
            raise jwt.InvalidTokenError("JWT audience is invalid") from exc
        except jwt.InvalidSignatureError as exc:
            raise jwt.InvalidTokenError("JWT signature verification failed") from exc
        except (TypeError, OverflowError) as exc:
            # PyJWT coerces NumericDate values with int(); non-scalars can escape its JWT errors.
            raise jwt.InvalidTokenError("JWT claims are malformed") from exc
        try:
            claims = _ClerkClaims.model_validate(payload)
        except ValidationError as exc:
            raise jwt.InvalidTokenError("JWT claims are malformed") from exc
        if claims.azp not in self._authorized_parties:
            raise jwt.InvalidTokenError("JWT authorized party is invalid")
        if claims.jti in self._revoked_token_ids:
            raise jwt.InvalidTokenError("JWT is revoked")
        role = _identity_role(claims.org_role)
        return Actor(
            user_id=claims.sub,
            tenant_id=claims.org_id,
            role=role,
            capabilities=capabilities_for_role(role),
            email=claims.email,
            token_reference="token_" + sha256(claims.jti.encode()).hexdigest(),
        )


@lru_cache(maxsize=1)
def _configured_verifier() -> ClerkJWTVerifier:
    return ClerkJWTVerifier(
        jwks_url=settings.clerk_jwks_url,
        issuer=settings.clerk_issuer,
        audience=settings.clerk_audience,
        authorized_parties=frozenset(settings.clerk_authorized_parties),
        revoked_token_ids=frozenset(settings.clerk_revoked_token_ids),
    )


async def authenticate_request(
    request: Request,
    verifier: ClerkJWTVerifier,
) -> Actor | None:
    """Authenticate exclusively from a verified Authorization bearer token."""
    scheme, separator, token = request.headers.get("Authorization", "").partition(" ")
    if scheme.lower() != "bearer" or separator != " " or not token:
        return None
    try:
        return verifier.verify(token)
    except jwt.InvalidTokenError:
        return None


async def get_current_user(
    request: Request,
    *,
    mandatory: bool = False,
) -> dict[str, str | None | frozenset[Capability]] | None:
    """Return a verified request user; never derive identity from request input."""
    if not settings.auth_enabled and not mandatory:
        return None
    actor = await authenticate_request(request, _configured_verifier())
    return actor.as_request_user() if actor is not None else None


async def require_auth(
    request: Request,
) -> dict[str, str | None | frozenset[Capability]]:
    """Require a verified production identity; no synthetic actor is created."""
    user = await get_current_user(request)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required. Provide a valid Bearer token.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user


__all__ = [
    "Capability",
    "ClerkJWTVerifier",
    "IdentityRole",
    "ServicePrincipalClaims",
    "ServicePrincipalScope",
    "authenticate_request",
    "capabilities_for_role",
    "get_current_user",
    "issue_service_principal_token",
    "require_auth",
    "verify_service_principal_token",
]
