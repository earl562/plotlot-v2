"""Identity contract pinned to the five-county staging deployment. No secrets required."""

import base64
import json
from collections.abc import Mapping

PREVIEW = "https://plotlot-v2-git-byright-five-county-engine-earl562s-projects.vercel.app"
ISSUER = "https://exciting-python-693.clerk.accounts.dev"
API = "https://plotlot-staging-api.onrender.com"
JWKS = ISSUER + "/.well-known/jwks.json"
PUBLISHABLE_KEY = "pk_test_" + base64.b64encode(
    (ISSUER.removeprefix("https://") + "$").encode()
).decode().rstrip("=")


class StagingIdentityError(ValueError):
    """Message contains only a field name, never an environment value."""


def verify_config(env: Mapping[str, str]) -> None:
    expected = {
        "CLERK_ISSUER": ISSUER,
        "CLERK_JWKS_URL": JWKS,
        "CLERK_AUDIENCE": "plotlot-staging-api",
    }
    for key, value in expected.items():
        if env.get(key) != value:
            raise StagingIdentityError(key)
    key = "CLERK_AUTHORIZED_PARTIES"
    try:
        parties = json.loads(env.get(key, ""))
    except ValueError:
        raise StagingIdentityError(key) from None
    if parties != [PREVIEW]:
        raise StagingIdentityError(key)
