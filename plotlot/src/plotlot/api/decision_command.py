"""Private, versioned comp evaluation frames. No capability in these frames is a public API input."""

from hashlib import sha256
import json
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, JsonValue, TypeAdapter, model_validator

from plotlot.api.identity_runner import InvalidWire, unique_fields

Digest = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$", min_length=64, max_length=64)]
Int = Annotated[int, Field(strict=True, ge=-(2**53 - 1), le=2**53 - 1)]
ScopeId = Annotated[str, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}$")]
Code = Annotated[str, Field(pattern=r"^[a-z][a-z:-]{0,64}$")]
Triple = Annotated[list[Int], Field(min_length=3, max_length=3)]


class Frame(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True, populate_by_name=False)


class SectionClosures(Frame):
    subject: Digest
    land: Digest
    finished_sale: Digest = Field(alias="finished-sale")
    yield_: Digest = Field(alias="yield")
    costs: Digest


class Prepared(Frame):
    packetSha256: Digest
    closures: SectionClosures | None
    blockers: list[Code] = Field(max_length=32)


class Event(Frame):
    eventId: ScopeId
    parcelId: Annotated[str, Field(pattern=r"^[0-9]{17}$")]
    saleDate: Annotated[str, Field(pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")]
    priceCents: Int
    areaSqft: Int
    transactionRef: Digest
    productRef: Digest
    sourcePageRef: Digest
    pageRow: Annotated[int, Field(ge=0, lt=256)]


class Disposition(Frame):
    sourcePageRef: Digest
    pageRow: Annotated[int, Field(ge=0, lt=256)]
    decision: Literal["included", "excluded", "duplicate", "ineligible"]
    reason: Code


class Lane(Frame):
    retrievalRef: Digest
    events: list[Event] = Field(max_length=256)
    dispositions: list[Disposition] = Field(max_length=256)
    range: Triple | None
    blocker: Code | None


class Lanes(Frame):
    land: Lane | None
    finished_sale: Lane | None = Field(alias="finished-sale")


class Economics(Frame):
    kind: Literal["mixed", "positive", "no-bid"]
    sellout: Triple
    nonLandCents: Int
    requiredProfitCents: Int
    financingCeilingCents: Int
    residual: Triple
    maximum: Annotated[list[Int | None], Field(min_length=3, max_length=3)]


class Evaluated(Prepared):
    version: Literal["internal-single-home-decision.v1"]
    approvalId: ScopeId
    principalId: ScopeId
    releaseStatus: Literal["blocked"]
    recommendedOffer: None
    lanes: Lanes
    economics: Economics | None

    @model_validator(mode="after")
    def check_priced_invariants(self):
        economics = self.economics
        if economics is None:
            return self
        if self.blockers or self.closures is None:
            raise ValueError("Blocked packet cannot expose calculated economics")
        for lane in (self.lanes.land, self.lanes.finished_sale):
            if (
                lane is None
                or lane.blocker
                or lane.range is None
                or len({event.eventId for event in lane.events}) < 2
                or not 0 < lane.range[0] <= lane.range[1] <= lane.range[2]
            ):
                raise ValueError("Missing or unordered supporting range")
        if economics.sellout != self.lanes.finished_sale.range:
            raise ValueError("Sellout does not match the approved finished lane")
        for cap, residual in zip(economics.maximum, economics.residual, strict=True):
            if cap is not None and not 0 < cap <= min(economics.financingCeilingCents, residual):
                raise ValueError("Acquisition maximum exceeds its support")
        return self


class PrepareResult(Frame):
    ok: Literal[True]
    op: Literal["prepare"]
    output: Prepared
    outputSha256: Digest


class EvaluateResult(Frame):
    ok: Literal[True]
    op: Literal["evaluate"]
    output: Evaluated
    outputSha256: Digest


class Failed(Frame):
    ok: Literal[False]
    code: Literal["invalid-input", "engine-unavailable"]


def _canonical(value: JsonValue, depth: int = 0) -> JsonValue:
    if (
        depth > 16
        or isinstance(value, float)
        or (type(value) is int and abs(value) > 9007199254740991)
    ):
        raise ValueError("Not bounded canonical decision JSON")
    if isinstance(value, dict):
        return {
            k: _canonical(value[k], depth + 1)
            for k in sorted(value, key=lambda s: s.encode("utf-16-be"))
        }
    if isinstance(value, list):
        return [_canonical(v, depth + 1) for v in value]
    return value


def canonical_bytes(value: JsonValue) -> bytes:
    # JS key order is UTF-16, not Unicode codepoint order. Reject unpaired surrogates.
    return json.dumps(_canonical(value), ensure_ascii=False, separators=(",", ":")).encode()


def decision_digest(value: JsonValue) -> str:
    return sha256(canonical_bytes(value)).hexdigest()


_RESULT = TypeAdapter(PrepareResult | EvaluateResult | Failed)


def decode_decision(output: bytearray) -> PrepareResult | EvaluateResult | Failed:
    if not output.endswith(b"}\n"):
        raise InvalidWire
    raw = json.loads(output.decode(), object_pairs_hook=unique_fields)
    if not isinstance(raw, dict) or type(raw.get("ok")) is not bool:
        raise InvalidWire
    parsed = _RESULT.validate_python(raw)
    if not isinstance(parsed, Failed) and decision_digest(raw["output"]) != parsed.outputSha256:
        raise InvalidWire
    return parsed
