"""Authenticated private packet admission; never a source of priced or externally released output."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response

from plotlot.api.auth import get_current_user
from plotlot.api.security_middleware import _actor_from_user
from plotlot.api.auth_types import Capability, Actor
from plotlot.api.identity_runner import LocalRunner, child_slot
from plotlot.api.identity_screen import receipt, screen_admission
from plotlot.api.workspace_admission import WorkspaceAdmission, admit_workspace
from plotlot.storage.deal_decisions import (
    Coordinate,
    DecisionIntent,
    DecisionMetadata,
    Stage,
    current_decision,
    lock_current_subject,
)
from plotlot.storage.identity_screen import find_start

router = APIRouter()
PATH = "/analyses/{analysis_id}/deal-decisions"
Admission = Annotated[WorkspaceAdmission, Depends(screen_admission)]


async def _verified_actor(request: Request, admission: WorkspaceAdmission) -> Actor:
    fresh = await get_current_user(request, mandatory=True)
    if fresh is None:
        raise HTTPException(401, "Authentication required")
    if (fresh["user_id"], fresh["tenant_id"], fresh.get("token_reference")) != (
        admission.actor.user_id,
        admission.clerk_organization_id,
        admission.actor.token_reference,
    ):
        raise HTTPException(403, "Workspace membership required")
    return _actor_from_user(fresh)


async def _handle(
    analysis_id: UUID,
    request: Request,
    admission: WorkspaceAdmission,
    response: Response,
    intent: DecisionIntent | None,
    stage: Stage,
) -> DecisionMetadata:
    bind = await find_start(admission, str(analysis_id))
    if bind is None:
        raise HTTPException(404, "Recorded identity parent required")
    # No grant or subject lock spans the remote identity-store read. The separate pure
    # decision child has no network/DB authority and is bounded while its inputs are locked.
    await admission.session.commit()
    with child_slot() as available:
        if not available:
            raise HTTPException(503, "Identity parent temporarily unavailable")
        parent = await receipt(bind, LocalRunner.configured())
    if parent.state != "recorded" or parent.revision != 1 or not parent.payload_sha256:
        raise HTTPException(503, "Identity parent temporarily unavailable")
    # Reverify after bounded child IO, then hold member, analysis, evidence rights, and
    # qualification together to the final commit. Do not use the previous transaction/role.
    fresh = await _verified_actor(request, admission)
    capability = (
        Capability.VIEW_ANALYSIS
        if intent is None
        else Capability.REVIEW_ANALYSIS
        if stage == "packet-approved"
        else Capability.RUN_ANALYSIS
    )
    async with admit_workspace(request, fresh, capability) as current:
        parcel = await lock_current_subject(current, bind)
        meta = await current_decision(
            Coordinate(current, bind, parent.payload_sha256, parcel), intent, stage
        )
        # A bounded evaluation may have crossed the signed token's expiry. Roll back
        # pending changes on denial while current domain-right/membership locks still hold.
        await _verified_actor(request, admission)
    response.headers["Cache-Control"] = "private, no-store"
    return meta


@router.get(PATH)
async def read_decision(
    analysis_id: UUID, request: Request, response: Response, admission: Admission
) -> DecisionMetadata:
    return await _handle(analysis_id, request, admission, response, None, "packet-recorded")


@router.post(PATH)
async def propose_packet(
    analysis_id: UUID,
    body: DecisionIntent,
    request: Request,
    response: Response,
    admission: Admission,
) -> DecisionMetadata:
    return await _handle(analysis_id, request, admission, response, body, "packet-recorded")


@router.post(PATH + "/approval")
async def approve_packet(
    analysis_id: UUID,
    body: DecisionIntent,
    request: Request,
    response: Response,
    admission: Admission,
) -> DecisionMetadata:
    return await _handle(analysis_id, request, admission, response, body, "packet-approved")
