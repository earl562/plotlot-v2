"""Start or read the immutable initial identity screen of an existing analysis."""

import json
from asyncio import CancelledError
from time import monotonic_ns
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field

from plotlot.api.identity_command import NewScreen, build_screen, load_intent
from plotlot.api.identity_runner import (
    FailureCode,
    LocalRunner,
    RunnerFailure,
    ScreenCode,
    child_slot,
    unavailable,
)
from plotlot.api.workspace_admission import WorkspaceAdmission, require_workspace_admission
from plotlot.storage.identity_screen import ScreenBinding, find_start, reserve_start
from plotlot.observability.logging import RunnerObservation, observe_runner

router = APIRouter()
PATH = "/analyses/{analysis_id}/identity-screen"
VERSION = "ByRightLocalInvocationV1"


def screen_admission(request: Request, workspace_id: UUID) -> WorkspaceAdmission:
    admission = require_workspace_admission(request, workspace_id)
    if set(request.query_params) != {"workspace_id"}:
        raise HTTPException(422, "Only a workspace selector is accepted")
    return admission


Admission = Annotated[WorkspaceAdmission, Depends(screen_admission)]


class StartScreen(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    idempotency_key: UUID
    expected_revision: int = Field(strict=True, ge=0, le=2147483646)


class ScreenReceipt(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    analysis_id: str
    run_id: str
    state: Literal["recorded", "dispatch-uncertain"]
    revision: Literal[1] | None = None
    payload_sha256: str | None = None
    code: ScreenCode | FailureCode | Literal["runner-busy"]
    pricing_status: Literal["unpriced"] | None = None
    release_status: Literal["blocked"] | None = None


def busy_receipt(binding: ScreenBinding, response: Response) -> ScreenReceipt:
    # A prior reservation is only being read. No child ever acquired a slot.
    observe_runner(
        RunnerObservation(binding.engine_run_id, "read", "not-dispatched", "runner-busy", 0)
    )
    response.status_code = 202
    response.headers["Retry-After"] = "1"
    return ScreenReceipt(
        analysis_id=binding.analysis_id,
        run_id=binding.run_id,
        state="dispatch-uncertain",
        code="runner-busy",
    )


async def receipt(
    binding: ScreenBinding, runner: LocalRunner | None, first: NewScreen | None = None
) -> ScreenReceipt:
    scope = {
        "tenantId": binding.tenant_id,
        "workspaceId": "workspace_" + binding.workspace_id,
        "analysisId": "analysis_" + binding.analysis_id,
        "runId": binding.run_id,
    }
    if first is None:
        envelope = {"version": VERSION, "op": "read", "scope": scope, "revision": 1}
    else:
        command = first.command
        append = {
            **scope,
            "hostRunId": command.host.host_run_id,
            "actorId": command.actor.actor_id,
            "idempotencyKey": command.host.idempotency_key,
            "expectedRevision": 0,
        }
        envelope = {
            "version": VERSION,
            "op": "execute",
            "append": append,
            "command": command.model_dump(mode="json"),
        }
    started = monotonic_ns()
    reason, outcome = "unexpected", "failed"
    try:
        result = await runner.invoke(json.dumps(envelope).encode()) if runner else unavailable()
        if runner is None:
            reason, outcome = "not-configured", "not-dispatched"
        elif isinstance(result, RunnerFailure):
            reason = result.diagnostic_reason
        else:
            reason, outcome = result.screen.code, "recorded"
    except CancelledError:
        reason = "cancelled"
        raise
    finally:
        observe_runner(
            RunnerObservation(
                binding.engine_run_id,
                "execute" if first else "read",
                outcome,
                reason,
                (monotonic_ns() - started) // 1_000_000,
            )
        )
    if isinstance(result, RunnerFailure):
        # Absence after dispatch cannot prove that observation never occurred. Never auto-reissue.
        return ScreenReceipt(
            analysis_id=binding.analysis_id,
            run_id=binding.run_id,
            state="dispatch-uncertain",
            code=result.code,
        )
    return ScreenReceipt(
        analysis_id=binding.analysis_id,
        run_id=binding.run_id,
        state="recorded",
        revision=1,
        payload_sha256=result.payloadSha256,
        code=result.screen.code,
        pricing_status=result.screen.pricingStatus,
        release_status=result.screen.releaseStatus,
    )


@router.post(PATH)
async def start_identity_screen(
    analysis_id: UUID, body: StartScreen, admission: Admission, response: Response
) -> ScreenReceipt:
    try:
        intent = await load_intent(admission, analysis_id)
    except HTTPException as exc:
        if exc.status_code == 422 and await find_start(admission, str(analysis_id)) is not None:
            raise HTTPException(409, "Initial screen intent changed") from None
        raise
    if body.expected_revision != 0:
        raise HTTPException(409, "Initial screen requires expected revision zero")
    screen = build_screen(intent, admission, body.idempotency_key)
    runner = LocalRunner.configured()
    with child_slot() as available:
        if not available or runner is None:
            prior = await find_start(admission, str(analysis_id))
            if prior is None:
                raise HTTPException(503, "Local identity engine busy or not configured")
            if (
                prior.idempotency_key != body.idempotency_key
                or prior.intent_sha256 != screen.intent_sha256
            ):
                raise HTTPException(
                    409, "Initial screen already reserved or idempotency intent changed"
                )
            if not available:
                return busy_receipt(prior, response)
        binding, inserted = await reserve_start(admission, str(analysis_id), screen)
        await admission.session.commit()  # publish reservation and release membership/subject locks
        result = await receipt(binding, runner, screen if inserted else None)
    if result.state == "dispatch-uncertain":
        response.status_code = 202
    return result


@router.get(PATH)
async def read_identity_screen(
    analysis_id: UUID, admission: Admission, response: Response
) -> ScreenReceipt:
    binding = await find_start(admission, str(analysis_id))
    if binding is None:
        raise HTTPException(404, "No initial screen found")
    await admission.session.commit()
    with child_slot() as available:
        if not available:
            return busy_receipt(binding, response)
        result = await receipt(binding, LocalRunner.configured())
    if result.state == "dispatch-uncertain":
        response.status_code = 202
    return result
