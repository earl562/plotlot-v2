"""Deployment contract for the five-county Preview, not a mock Clerk login."""

import json

import pytest

from plotlot.staging_identity import verify_config


PREVIEW = "https://plotlot-v2-git-byright-five-county-engine-earl562s-projects.vercel.app"
ISSUER = "https://exciting-python-693.clerk.accounts.dev"
CONFIG = {
    "CLERK_ISSUER": ISSUER,
    "CLERK_JWKS_URL": ISSUER + "/.well-known/jwks.json",
    "CLERK_AUDIENCE": "plotlot-staging-api",
    "CLERK_AUTHORIZED_PARTIES": json.dumps([PREVIEW]),
}


def test_current_isolated_preview_identity_is_accepted():
    verify_config(CONFIG)


@pytest.mark.parametrize(
    ("key", "wrong"),
    [
        ("CLERK_ISSUER", "https://other.clerk.accounts.dev"),
        ("CLERK_JWKS_URL", "https://other.clerk.accounts.dev/.well-known/jwks.json"),
        ("CLERK_AUDIENCE", "plotlot-local"),
        ("CLERK_AUTHORIZED_PARTIES", json.dumps([PREVIEW, "https://plotlot.app"])),
        ("CLERK_AUTHORIZED_PARTIES", ""),
    ],
)
def test_bad_config_names_the_setting_without_echoing_its_value(key, wrong):
    with pytest.raises(ValueError) as error:
        verify_config({**CONFIG, key: wrong})
    assert str(error.value) == key
