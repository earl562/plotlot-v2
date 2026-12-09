"""Fixed-entry, bounded subprocess transport. Callers supply only the explicit child environment."""

import os
from pathlib import Path
import shutil
import subprocess
from typing import TYPE_CHECKING

import anyio
from fastapi import HTTPException

if TYPE_CHECKING:
    from plotlot.api.decision_command import EvaluateResult, PrepareResult


async def bounded_bytes(
    node: Path, module: Path, payload: bytes, env: dict[str, str], limit: int, timeout: float
) -> bytearray:
    if len(payload) > limit:
        raise ValueError("Frame exceeds configured limit")
    with anyio.fail_after(timeout):
        async with await anyio.open_process(
            [str(node), str(module)],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            env=env,
            cwd=module.parent,
        ) as process:
            assert process.stdin is not None and process.stdout is not None
            try:
                await process.stdin.send(payload)
                await process.stdin.aclose()
                output = bytearray()
                async for block in process.stdout:
                    if len(output) + len(block) > limit:
                        raise OSError("Child output exceeds configured limit")
                    output.extend(block)
                if await process.wait() != 0:
                    raise OSError("Child failed")
                return output
            finally:
                if process.returncode is None:
                    try:
                        process.kill()
                    except ProcessLookupError:
                        pass


async def invoke_decision(payload: bytes) -> "PrepareResult | EvaluateResult":
    from plotlot.api.decision_command import Failed, decode_decision
    from plotlot.api.identity_runner import MODULE, InvalidWire, child_slot

    if len(payload) > 65536:
        raise HTTPException(422, "Decision packet exceeds private invocation limit")
    node = shutil.which("node")
    if (
        os.environ.get("PLOTLOT_BYRIGHT_LOCAL_RUNNER") != "1"
        or node is None
        or not MODULE.is_file()
    ):
        raise HTTPException(503, "Private decision engine unavailable")
    with child_slot() as slot:
        if not slot:
            raise HTTPException(503, "Private decision engine busy")
        try:
            raw = await bounded_bytes(Path(node).resolve(), MODULE, payload, {}, 65536, 8)
            result = decode_decision(raw)
        except (
            InvalidWire,
            ValueError,
            RecursionError,
            TimeoutError,
            OSError,
            anyio.BrokenResourceError,
            anyio.ClosedResourceError,
        ):
            raise HTTPException(503, "Private decision engine unavailable") from None
    if isinstance(result, Failed):
        raise HTTPException(
            422 if result.code == "invalid-input" else 503, "Private decision unavailable"
        )
    return result
