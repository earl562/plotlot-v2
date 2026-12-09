"""Bind a verified Clerk identity to a single host workspace and DB transaction."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, nullcontext
from dataclasses import dataclass
from uuid import UUID

from fastapi import HTTPException, Request, status
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError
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
async def bounded_listing(session: AsyncSession) -> AsyncIterator[None]:
    """Bound grant locks and slow reads without changing other workspace operations."""
    try:
        await session.execute(
            text("""SELECT set_config('lock_timeout','1500ms',true),
                                  set_config('statement_timeout','5s',true)""")
        )
        yield
    except DBAPIError as exc:
        if getattr(exc.orig, "sqlstate", None) not in {"55P03", "57014"}:
            raise
        raise HTTPException(
            503, "Selection temporarily unavailable", headers={"Cache-Control": "private, no-store"}
        ) from None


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
        bounded_read = request.scope.get("method") == "GET" and (
            request.scope.get("path", "").endswith("/parcel-map")
            or (
                request.scope.get("path") == "/api/v1/analyses"
                and request.query_params.get("view") == "identity-picker"
            )
        )
        async with (
            await get_session() as session,
            session.begin(),
            bounded_listing(session) if bounded_read else nullcontext(),
        ):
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
