"""Exercise the same HTTP boundary as the live check; no Clerk user or admin credential."""

import base64
import json
import time
from datetime import date

import httpx
import pytest

from plotlot.staging_preflight import preflight, signed_directory


def test_signin_shell_with_other_clerk_does_not_count_as_ready():
    seen = []

    def handler(request):
        seen.append(str(request.url))
        return httpx.Response(
            200,
            text='<script data-clerk-js-script="true" src="https://other.clerk.accounts.dev/clerk.js"></script>',
        )

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        result = preflight(client)
    assert result == {"ok": False, "failed": "preview_clerk", "signed_in": "not_tested"}
    assert seen == [
        "https://plotlot-v2-git-byright-five-county-engine-earl562s-projects.vercel.app/sign-in"
    ]


@pytest.mark.parametrize("broken", ["clerk_discovery", "staging_database", "anonymous_directory"])
def test_bad_public_boundary_is_named_even_when_provider_returns_200(broken):
    issuer = "https://exciting-python-693.clerk.accounts.dev"
    pk = "pk_test_" + base64.b64encode(b"exciting-python-693.clerk.accounts.dev$").decode().rstrip(
        "="
    )

    def handler(request):
        path = request.url.path
        if path == "/sign-in":
            return httpx.Response(
                200,
                text=f'<script data-clerk-js-script="true" data-clerk-publishable-key="{pk}" src="{issuer}/clerk.js"></script>',
            )
        if path == "/.well-known/openid-configuration":
            return httpx.Response(
                200,
                json={
                    "issuer": issuer,
                    "jwks_uri": (
                        "https://other.invalid/keys"
                        if broken == "clerk_discovery"
                        else issuer + "/.well-known/jwks.json"
                    ),
                },
            )
        if path == "/health":
            return httpx.Response(
                200,
                json={
                    "checks": {
                        "database": (
                            "error: private detail" if broken == "staging_database" else "ok"
                        )
                    }
                },
            )
        assert path == "/api/v1/me/workspace-options"
        return httpx.Response(200, json={"items": [], "next_cursor": None})

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        assert preflight(client) == {"ok": False, "failed": broken, "signed_in": "not_tested"}


def _test_token(issuer):
    def part(obj):
        return base64.urlsafe_b64encode(json.dumps(obj).encode()).rstrip(b"=").decode()

    return ".".join(
        [
            part({"alg": "RS256"}),
            part(
                {
                    "iss": issuer,
                    "aud": "plotlot-staging-api",
                    "exp": int(time.time()) + 60,
                    "azp": "https://plotlot-v2-git-byright-five-county-engine-earl562s-projects.vercel.app",
                }
            ),
            "synthetic",
        ]
    )


def test_sleeping_staging_service_gets_one_warmup_but_database_error_is_terminal():
    from plotlot import staging_preflight as probe

    statuses = iter([None, "ok", "error"])
    seen = []

    def health(request):
        assert str(request.url) == "https://plotlot-staging-api.onrender.com/health"
        seen.append(request.url)
        value = next(statuses)
        if value is None:
            raise httpx.ReadTimeout("cold request", request=request)
        return httpx.Response(200, json={"checks": {"database": value}})

    with httpx.Client(transport=httpx.MockTransport(health)) as client:
        assert probe.staging_db_ready(client) is True
        assert probe.staging_db_ready(client) is False
    assert len(seen) == 3


@pytest.mark.parametrize(
    ("day", "expected"),
    [
        (date(2026, 12, 9), None),
        (date(2026, 12, 25), "private_hosted_db_expires_soon"),
        (date(2027, 1, 8), "private_hosted_db_expiry_reached"),
    ],
)
def test_private_hosted_deadline_is_visible_before_e2e_needs_the_database(day, expected):
    from plotlot import staging_preflight as probe

    assert probe.hosted_expiry_warning(day) == expected


def test_unrelated_token_never_leaves_runner():
    with httpx.Client(
        transport=httpx.MockTransport(lambda _: pytest.fail("unexpected request"))
    ) as client:
        assert not signed_directory(client, _test_token("https://somewhere-else.invalid"))


@pytest.mark.parametrize(
    ("status", "data", "expected"),
    [
        (200, {"items": [], "next_cursor": None}, True),
        (200, {"items": [{"name": "unexpected access"}], "next_cursor": None}, False),
        (401, {"detail": "Authentication required"}, False),
        (307, {}, False),
    ],
)
def test_only_empty_qa_directory_counts_as_signed_in(status, data, expected):
    def handler(request):
        assert (
            str(request.url)
            == "https://plotlot-staging-api.onrender.com/api/v1/me/workspace-options"
        )
        assert request.headers["Authorization"].startswith("Bearer ")
        return httpx.Response(status, json=data, headers={"Location": "https://elsewhere.invalid"})

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        assert (
            signed_directory(client, _test_token("https://exciting-python-693.clerk.accounts.dev"))
            is expected
        )
