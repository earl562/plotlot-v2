"""Private process transport: prove output limits, deadlines, redaction and config isolation."""

from pathlib import Path
import shutil

import pytest

from plotlot.api import identity_runner
from plotlot.api.identity_runner import LocalRunner, RunnerFailure
from plotlot.config import settings


@pytest.mark.parametrize(
    "dsn",
    [
        "postgresql://runner:pw@localhost/%68ostdb",
        "postgresql://%61pp:pw@localhost/enginedb",
        "postgresql://runner:pw@localhost/enginedb?database=hostdb",
        "postgresql://runner:pw@localhost/enginedb?user=app",
    ],
)
def test_namespace_comparison_cannot_be_overridden(
    dsn: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(identity_runner, "MODULE", Path(__file__))
    monkeypatch.setattr(settings, "database_url", "postgresql+asyncpg://app@localhost/hostdb")
    monkeypatch.setenv("PLOTLOT_BYRIGHT_LOCAL_RUNNER", "1")
    monkeypatch.setenv("BYRIGHT_ENGINE_DATABASE_URL", dsn)
    assert LocalRunner.configured() is None


@pytest.mark.parametrize(
    ("script", "code"),
    [
        (
            "process.stdout.write('{\u0022ok\u0022:false,\u0022code\u0022:\u0022not-found\u0022}')",
            "engine-unavailable",
        ),
        (
            "console.log('{\u0022ok\u0022:true,\u0022ok\u0022:false,\u0022code\u0022:\u0022not-found\u0022}')",
            "engine-unavailable",
        ),
        (
            "console.log('{\u0022ok\u0022:0,\u0022code\u0022:\u0022not-found\u0022}')",
            "engine-unavailable",
        ),
        (
            "process.stdout.write('x'.repeat(70_000)); setInterval(()=>{},1000)",
            "engine-unavailable",
        ),
        ("process.exit(2)", "engine-unavailable"),
        ("setInterval(()=>{},1000)", "engine-unavailable"),
        (
            "console.log(JSON.stringify({ok:false,code:process.env.SYNTHETIC_HOST_SECRET ? 'invalid-input':'not-found'}))",
            "not-found",
        ),
    ],
)
async def test_private_child_result_is_bounded_and_redacted(
    script: str, code: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Fault-inject artifacts only at the fixed, server-owned module binding, never via HTTP/env.
    module = tmp_path / "fault.cjs"
    module.write_text(script)
    monkeypatch.setattr(identity_runner, "MODULE", module)
    monkeypatch.setattr(identity_runner, "TIMEOUT_SECONDS", 1)
    monkeypatch.setenv("SYNTHETIC_HOST_SECRET", "must-not-inherit")
    executable = shutil.which("node")
    assert executable is not None
    result = await LocalRunner(Path(executable), "synthetic-local-dsn", False).invoke(b"{}")
    assert isinstance(result, RunnerFailure)
    assert result.code == code
