"""Bind a verified Clerk identity to a single host workspace and DB transaction."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from uuid import UUID

from fastapi import HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from plotlot.api.auth_types import Actor, Capability
from plotlot.security.context import reset_tenant, set_tenant
from plotlot.security.membership import actor_with_persisted_role
from plotlot.storage.db import get_session
from plotlot.storage.models import WorkspaceMember


@dataclass(frozen=True, slots=True)
class WorkspaceAdmission:
    workspace_id: str
    actor: Actor
    session: AsyncSession
    clerk_organization_id: str


def _forbidden() -> HTTPException:
    return HTTPException(status.HTTP_403_FORBIDDEN, "Workspace membership required")


def _requested_workspace(request: Request) -> str:
    targets = request.query_params.getlist("workspace_id")
    if len(targets) != 1 or "tenant_id" in request.query_params:
        raise _forbidden()
    try:
        return str(UUID(targets[0]))
    except ValueError:
        raise _forbidden() from None


@asynccontextmanager
async def admit_workspace(
    request: Request, verified: Actor, capability: Capability
) -> AsyncIterator[WorkspaceAdmission]:
    organization = verified.tenant_id
    if not organization or not organization.strip() or not verified.user_id.strip():
        raise _forbidden()
    workspace_id = _requested_workspace(request)
    tenant = set_tenant(workspace_id)
    try:
        async with await get_session() as session, session.begin():
            role = await session.scalar(
                select(WorkspaceMember.role)
                .where(
                    WorkspaceMember.workspace_id == workspace_id,
                    WorkspaceMember.user_id == verified.user_id,
                    WorkspaceMember.clerk_organization_id == organization,
                )
                .with_for_update(read=True)
            )
            actor = actor_with_persisted_role(verified, workspace_id, role)
            if actor is None or capability not in actor.capabilities:
                raise _forbidden()
            yield WorkspaceAdmission(workspace_id, actor, session, organization)
    finally:
        reset_tenant(tenant)


def require_workspace_admission(request: Request, workspace_id: UUID) -> WorkspaceAdmission:
    """Fail closed if this router is mounted without workspace authorization middleware."""
    admission = getattr(request.state, "workspace_admission", None)
    if not isinstance(admission, WorkspaceAdmission) or str(workspace_id) != admission.workspace_id:
        raise _forbidden()
    return admission
