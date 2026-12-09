"""Bounded read models; workspace names still require ordinary workspace-scoped RLS."""

from uuid import UUID

from pydantic import BaseModel, Field
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from plotlot.api.auth_types import Actor, Capability, IdentityRole
from plotlot.security.membership import actor_with_persisted_role
from plotlot.storage.models import Analysis, Project, Site, Workspace, WorkspaceMember

PAGE = 25
_UUID_PATTERN = "^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$"


class WorkspaceOption(BaseModel):
    workspace_id: UUID
    name: str = Field(min_length=1, max_length=200)
    can_start_identity: bool


class WorkspaceOptions(BaseModel):
    items: list[WorkspaceOption] = Field(max_length=PAGE)
    next_cursor: UUID | None


class AnalysisOption(BaseModel):
    workspace_id: UUID
    analysis_id: UUID
    project_id: UUID
    site_id: UUID
    name: str = Field(min_length=1, max_length=200)


class AnalysisOptions(BaseModel):
    items: list[AnalysisOption] = Field(max_length=PAGE)
    next_cursor: UUID | None
    can_start_identity: bool


class DirectoryChanged(Exception):
    """A candidate grant disappeared or became ineligible before its scoped read."""


async def workspace_options(
    session: AsyncSession, verified: Actor, after: UUID | None
) -> WorkspaceOptions:
    if not session.in_transaction():
        raise RuntimeError("Discovery requires an explicit transaction through disclosure")
    subject, org = verified.user_id, verified.tenant_id
    if not subject.strip() or not org or not org.strip():
        raise ValueError("Verified organization and subject required")
    await session.execute(
        text("""SELECT set_config('app.tenant_id','',true),
            set_config('app.directory_subject',:subject,true),
            set_config('app.directory_org',:org,true)"""),
        {"subject": subject, "org": org},
    )
    grants = (WorkspaceMember.user_id == subject, WorkspaceMember.clerk_organization_id == org)
    ids = select(WorkspaceMember.workspace_id).where(
        *grants,
        WorkspaceMember.workspace_id.regexp_match(_UUID_PATTERN),
        WorkspaceMember.role.in_([*IdentityRole, "member"]),
    )
    if after is not None:
        ids = ids.where(WorkspaceMember.workspace_id > str(after))
    candidates = (
        await session.scalars(ids.order_by(WorkspaceMember.workspace_id).limit(PAGE + 1))
    ).all()
    # End directory authority before any read of names. Each visible name and role
    # is read together under its own workspace scope, with the grant locked.
    await session.execute(
        text("""SELECT set_config('app.directory_subject','',true),
        set_config('app.directory_org','',true)""")
    )
    visible = []
    for workspace in candidates:
        await session.execute(
            text("SELECT set_config('app.tenant_id',:ws,true)"), {"ws": workspace}
        )
        row = (
            await session.execute(
                select(Workspace.name, WorkspaceMember.role)
                .join(WorkspaceMember, WorkspaceMember.workspace_id == Workspace.id)
                .where(*grants, Workspace.id == workspace)
                .with_for_update(read=True)
            )
        ).one_or_none()
        if row is None:
            raise DirectoryChanged
        actor = actor_with_persisted_role(verified, workspace, row.role)
        if actor is None or Capability.VIEW_ANALYSIS not in actor.capabilities:
            raise DirectoryChanged
        visible.append(
            WorkspaceOption(
                workspace_id=UUID(workspace),
                name=row.name or "Unnamed workspace",
                can_start_identity=Capability.RUN_ANALYSIS in actor.capabilities,
            )
        )
    return WorkspaceOptions(
        items=visible[:PAGE],
        next_cursor=visible[PAGE - 1].workspace_id if len(visible) > PAGE else None,
    )


async def analysis_options(
    session: AsyncSession, workspace_id: str, actor: Actor, after: UUID | None, exact: UUID | None
) -> AnalysisOptions:
    query = (
        select(
            Analysis.id.label("analysis_id"),
            Analysis.workspace_id,
            Analysis.name,
            Analysis.project_id,
            Analysis.site_id,
        )
        .join(Project, Project.id == Analysis.project_id)
        .join(Site, Site.id == Analysis.site_id)
        .where(
            Analysis.workspace_id == workspace_id,
            Project.workspace_id == workspace_id,
            Site.workspace_id == workspace_id,
            Site.project_id == Project.id,
            Analysis.id.regexp_match(_UUID_PATTERN),
            Project.id.regexp_match(_UUID_PATTERN),
            Site.id.regexp_match(_UUID_PATTERN),
            Analysis.name != "",
        )
    )
    if after is not None:
        query = query.where(Analysis.id > str(after))
    if exact is not None:
        query = query.where(Analysis.id == str(exact))
    rows = (await session.execute(query.order_by(Analysis.id).limit(PAGE + 1))).mappings().all()
    items = [AnalysisOption.model_validate(row) for row in rows[:PAGE]]
    return AnalysisOptions(
        items=items,
        next_cursor=items[-1].analysis_id if len(rows) > PAGE else None,
        can_start_identity=Capability.RUN_ANALYSIS in actor.capabilities,
    )
