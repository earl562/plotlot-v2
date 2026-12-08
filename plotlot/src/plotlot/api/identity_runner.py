"""Bounded, server-owned process transport. Never inherit host credentials or child diagnostics."""

import json
import os
import re
import shutil
import subprocess
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final, Literal
from urllib.parse import unquote, urlsplit

import anyio
from pydantic import BaseModel, ConfigDict, Field, JsonValue, TypeAdapter, ValidationError

from plotlot.config import settings

MODULE: Final = (
    Path(__file__).resolve().parents[4] / "byright/packages/workflows/dist/local-runner.js"
)
LIMIT: Final = 65536
TIMEOUT_SECONDS: Final = 35
CHILDREN: Final = anyio.CapacityLimiter(4)


@contextmanager
def child_slot() -> Iterator[bool]:
    """Never queue while a workspace grant is locked; reserve only when dispatch can start."""
    try:
        CHILDREN.acquire_nowait()
    except anyio.WouldBlock:
        yield False
        return
    try:
        yield True
    finally:
        CHILDREN.release()


type ScreenCode = Literal[
    "unsupported-scope",
    "run-window-invalid",
    "identity-conflict",
    "identity-unavailable",
    "identity-ambiguous",
    "requested-scope-complete",
]
type FailureCode = Literal[
    "invalid-input",
    "not-found",
    "stale-revision",
    "idempotency-conflict",
    "run-binding-conflict",
    "integrity-failed",
    "unsafe-role",
    "engine-unavailable",
]


class PrivateWireModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)


class IdentityStages(PrivateWireModel):
    identity: Literal["not-started", "completed", "blocked"]
    localTruth: Literal["not-started"]
    legalCapacity: Literal["not-started"]
    developmentPrograms: Literal["not-started"]
    marketEvidence: Literal["not-started"]
    underwriting: Literal["not-started"]
    review: Literal["not-started"]


class Counts(PrivateWireModel):
    land: Literal[0]
    finished_sale: Literal[0] = Field(alias="finished-sale")


class PublicScreenFields(PrivateWireModel):
    """Identity-only wire subset. R6 owns trace semantics, hashing and canonicalization."""

    executionScope: Literal["candidate-screen-only"]
    legalCapacityStatus: Literal["not-adjudicated"]
    trace: list[Literal["identity"]] = Field(max_length=1)
    stages: IdentityStages
    candidateCounts: Counts
    salesAttempts: list[JsonValue] = Field(max_length=0)
    code: ScreenCode
    pricingStatus: Literal["unpriced"]
    releaseStatus: Literal["blocked"]
    decision: Literal["review"]
    verifiedCompCount: Literal[0]


class StoredScreen(PrivateWireModel):
    ok: Literal[True]
    revision: int = Field(ge=1, le=1)
    payloadSha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    screen: PublicScreenFields


class RunnerFailure(PrivateWireModel):
    ok: Literal[False]
    code: FailureCode


WIRE_RESULT: Final[TypeAdapter[StoredScreen | RunnerFailure]] = TypeAdapter(
    StoredScreen | RunnerFailure
)


def unavailable() -> RunnerFailure:
    return RunnerFailure(ok=False, code="engine-unavailable")


class InvalidWire(Exception):
    """Child output is not a single unambiguous v1 JSON frame."""


def unique_fields(pairs: list[tuple[str, JsonValue]]) -> dict[str, JsonValue]:
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise InvalidWire
    return fields


def decode_frame(output: bytearray) -> StoredScreen | RunnerFailure:
    if not output.endswith(b"}\n"):
        raise InvalidWire
    value = json.loads(output.decode("utf-8"), object_pairs_hook=unique_fields)
    if not isinstance(value, dict) or type(value.get("ok")) is not bool:
        raise InvalidWire
    return WIRE_RESULT.validate_python(value)


@dataclass(frozen=True, slots=True)
class LocalRunner:
    node: Path
    database_url: str = field(repr=False)
    live: bool

    @staticmethod
    def configured() -> "LocalRunner | None":
        if os.environ.get("PLOTLOT_BYRIGHT_LOCAL_RUNNER") != "1":
            return None
        database_url = os.environ.get("BYRIGHT_ENGINE_DATABASE_URL", "")
        try:
            engine, host = urlsplit(database_url), urlsplit(settings.database_url)
            # Require separate named databases AND roles even if PostgreSQL hosts differ.
            if (
                engine.scheme not in {"postgres", "postgresql"}
                or not engine.hostname
                or engine.query
                or engine.fragment
                or not engine.username
                or not engine.password
                or re.fullmatch(r"/[A-Za-z0-9_-]+", engine.path) is None
                or unquote(engine.username) == unquote(host.username or "")
                or unquote(engine.path) in {"", "/", unquote(host.path)}
            ):
                return None
        except ValueError:
            return None
        node = shutil.which("node")
        if node is None or not MODULE.is_file():
            return None
        return LocalRunner(
            Path(node).resolve(), database_url, os.environ.get("BYRIGHT_PBC_PARCEL_LIVE") == "1"
        )

    async def invoke(self, payload: bytes) -> StoredScreen | RunnerFailure:
        if len(payload) > LIMIT:
            return RunnerFailure(ok=False, code="invalid-input")
        env = {
            "BYRIGHT_ENGINE_DATABASE_URL": self.database_url,
            "BYRIGHT_PBC_PARCEL_LIVE": "1" if self.live else "0",
        }
        try:
            with anyio.fail_after(TIMEOUT_SECONDS):
                async with await anyio.open_process(
                    [str(self.node), str(MODULE)],
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.DEVNULL,
                    env=env,
                    cwd=MODULE.parent,
                ) as process:
                    assert process.stdin is not None and process.stdout is not None
                    try:
                        await process.stdin.send(payload)
                        await process.stdin.aclose()
                        output = bytearray()
                        async for block in process.stdout:
                            if len(output) + len(block) > LIMIT:
                                return unavailable()
                            output.extend(block)
                        if await process.wait() != 0:
                            return unavailable()
                    finally:
                        if process.returncode is None:
                            try:
                                process.kill()
                            except ProcessLookupError:
                                pass  # exited between poll and kill
                    return decode_frame(output)
        except (
            OSError,
            TimeoutError,
            InvalidWire,
            ValidationError,
            UnicodeDecodeError,
            json.JSONDecodeError,
            RecursionError,
            anyio.BrokenResourceError,
            anyio.ClosedResourceError,
        ):
            return unavailable()
