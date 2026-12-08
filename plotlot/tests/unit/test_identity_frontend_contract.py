"""The frontend contract must match the public Python models, not the engine wire types."""

import json
from pathlib import Path

from plotlot.api.identity_screen import ScreenReceipt, StartScreen


def test_frontend_identity_contract_matches_public_models() -> None:
    path = Path(__file__).resolve().parents[2] / "frontend/src/lib/identity-screen.generated.ts"
    source = path.read_text(encoding="utf-8") if path.exists() else ""
    assert source.startswith("// Generated")
    document = json.loads(
        source.split("export const identityContract = ", 1)[1].removesuffix(" as const;\n")
    )
    assert document == {
        "start": StartScreen.model_json_schema(),
        "receipt": ScreenReceipt.model_json_schema(),
    }
