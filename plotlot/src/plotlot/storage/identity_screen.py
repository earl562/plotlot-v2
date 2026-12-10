"""Persist the single initial screen permission before its only dispatch."""

from dataclasses import dataclass
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import text

from plotlot.api.identity_command import NewScreen, tenant_id
from plotlot.api.workspace_admission import WorkspaceAdmission


@dataclass(frozen=True, slots=True)
class ScreenBinding:
    tenant_id: str
    workspace_id: str
    analysis_id: str
    engine_run_id: UUID
    idempotency_key: UUID
    intent_sha256: str

    @property
    def run_id(self) -> str:
        return "engrun_" + str(self.engine_run_id)


async def find_start(admission: WorkspaceAdmission, analysis_id: str) -> ScreenBinding | None:
    row = (
        (
            await admission.session.execute(
                text("""
        SELECT r.tenant_id,r.workspace_id,r.analysis_id,r.engine_run_id,r.idempotency_key,r.intent_sha256
        FROM plotlot.identity_screen_starts r
        JOIN public.analyses a ON a.id=r.analysis_id AND a.workspace_id=r.workspace_id
        JOIN public.projects p ON p.id=r.project_id AND p.id=a.project_id AND p.workspace_id=a.workspace_id
        JOIN public.sites s ON s.id=r.site_id AND s.id=a.site_id AND s.project_id=p.id AND s.workspace_id=a.workspace_id
        WHERE r.workspace_id=:workspace AND r.tenant_id=:tenant AND r.analysis_id=:analysis
    """),
                {
                    "workspace": admission.workspace_id,
                    "tenant": tenant_id(admission),
                    "analysis": analysis_id,
                },
            )
        )
        .mappings()
        .one_or_none()
    )
    return ScreenBinding(**row) if row is not None else None


async def reserve_start(
    admission: WorkspaceAdmission, analysis_id: str, screen: NewScreen
) -> tuple[ScreenBinding, bool]:
    cmd = screen.command
    key = UUID(cmd.host.idempotency_key)
    binding = ScreenBinding(
        cmd.host.tenant_id,
        admission.workspace_id,
        analysis_id,
        screen.engine_run_id,
        key,
        screen.intent_sha256,
    )
    inserted = await admission.session.scalar(
        text("""
        INSERT INTO plotlot.identity_screen_starts
        (workspace_id,analysis_id,project_id,site_id,tenant_id,actor_id,token_reference,idempotency_key,
         intent_sha256,request_sha256,request_id,host_run_id,engine_run_id,submitted_at)
        VALUES (:workspace,:analysis,:project,:site,:tenant,:actor,:token,:key,:intent,:digest,:request,
                :host,:engine,:submitted)
        ON CONFLICT DO NOTHING RETURNING true
    """),
        {
            "workspace": admission.workspace_id,
            "analysis": analysis_id,
            "project": screen.project_id,
            "site": cmd.opportunity.external_id,
            "tenant": cmd.host.tenant_id,
            "actor": cmd.actor.actor_id,
            "token": cmd.actor.token_id,
            "key": key,
            "intent": screen.intent_sha256,
            "digest": cmd.host.request_sha256,
            "request": screen.request_id,
            "host": screen.host_run_id,
            "engine": screen.engine_run_id,
            "submitted": cmd.host.submitted_at,
        },
    )
    if inserted:
        return binding, True
    prior = await find_start(admission, analysis_id)
    if prior is None or prior.idempotency_key != key or prior.intent_sha256 != screen.intent_sha256:
        raise HTTPException(409, "Initial screen already reserved or idempotency intent changed")
    return prior, False
