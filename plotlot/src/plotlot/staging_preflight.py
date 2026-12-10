"""Read-only, no-credential check of the public five-county staging boundaries."""

import argparse
import base64
import json
import re
import sys
import time
from datetime import UTC, date, datetime
from html.parser import HTMLParser
from urllib.parse import urlsplit

import httpx

from plotlot.staging_identity import API, ISSUER, JWKS, PREVIEW, PUBLISHABLE_KEY


def hosted_expiry_warning(today: date) -> str | None:
    # Operational reminder from the provider receipt; never substitute a date for a live check.
    days = (date(2027, 1, 8) - today).days
    if days <= 0:
        return "private_hosted_db_expiry_reached"
    return "private_hosted_db_expires_soon" if days <= 14 else None


class _ClerkScripts(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.matches: list[bool] = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "script" and "data-clerk-js-script" in a:
            src = urlsplit(a.get("src") or "")
            self.matches.append(
                a.get("data-clerk-js-script") == "true"
                and a.get("data-clerk-publishable-key") == PUBLISHABLE_KEY
                and (src.scheme, src.netloc) == ("https", urlsplit(ISSUER).netloc)
            )


def staging_db_ready(client: httpx.Client) -> bool:
    # A sleeping free web service can outlast one read. Retry only this idempotent GET,
    # never a database error returned by the app, an identity failure, or a product write.
    for attempt in range(2):
        try:
            result = client.get(API + "/health", follow_redirects=False)
        except httpx.ReadTimeout:
            if attempt == 0:
                continue
            raise
        if attempt == 0 and result.status_code in {502, 503, 504}:
            continue
        return result.raise_for_status().json().get("checks", {}).get("database") == "ok"
    return False


def preflight(client: httpx.Client) -> dict:
    step = "preview_clerk"
    try:
        page = client.get(PREVIEW + "/sign-in", follow_redirects=False)
        parser = _ClerkScripts()
        parser.feed(page.text)
        if page.status_code != 200 or parser.matches != [True]:
            raise ValueError

        step = "clerk_discovery"
        discovery = client.get(ISSUER + "/.well-known/openid-configuration", follow_redirects=False)
        oidc = discovery.raise_for_status().json()
        if oidc.get("issuer") != ISSUER or oidc.get("jwks_uri") != JWKS:
            raise ValueError

        step = "staging_database"
        if not staging_db_ready(client):
            raise ValueError

        step = "anonymous_directory"
        denied = client.get(API + "/api/v1/me/workspace-options", follow_redirects=False)
        if denied.status_code != 401 or denied.json() != {"detail": "Authentication required"}:
            raise ValueError
    except (httpx.HTTPError, AttributeError, ValueError):
        # Provider errors and health payloads can contain operational detail. Never echo them.
        return {"ok": False, "failed": step, "signed_in": "not_tested"}
    return {
        "ok": True,
        "passed": ["preview_clerk", "clerk_discovery", "staging_database", "anonymous_directory"],
        "signed_in": "not_tested",
    }


def signed_directory(client: httpx.Client, token: str) -> bool:
    # Unverified claims are only an egress safety check. The staging API verifies the signature,
    # expiry and organization. Never send an unknown issuer's token, nor follow a redirect.
    try:
        if len(token) > 8192 or not re.fullmatch(r"[\w-]+\.[\w-]+\.[\w-]+", token, re.ASCII):
            return False
        payload = token.split(".")[1]
        claims = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
        if not (
            claims.get("iss") == ISSUER
            and claims.get("azp") == PREVIEW
            and claims.get("aud") == "plotlot-staging-api"
            and type(claims.get("exp")) is int
            and claims["exp"] > time.time()
        ):
            return False
        response = client.get(
            API + "/api/v1/me/workspace-options",
            headers={"Authorization": "Bearer " + token},
            follow_redirects=False,
        )
        return response.status_code == 200 and response.json() == {"items": [], "next_cursor": None}
    except (ValueError, AttributeError, httpx.HTTPError):
        return False


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--session-stdin",
        action="store_true",
        help="read a short-lived QA session from a trusted pipe; never an admin key",
    )
    args = parser.parse_args()
    with httpx.Client(trust_env=False, timeout=httpx.Timeout(75, connect=10)) as client:
        result = preflight(client)
        if args.session_stdin and result["ok"]:
            token = (
                ""
                if sys.stdin.isatty()
                else sys.stdin.buffer.read(8194).strip().decode("ascii", errors="replace")
            )
            if signed_directory(client, token):
                result["signed_in"] = "passed_staging_api"
            else:
                result.update(ok=False, failed="signed_directory", signed_in="not_verified")
    if warning := hosted_expiry_warning(datetime.now(UTC).date()):
        result["warning"] = warning
    print(json.dumps(result))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
