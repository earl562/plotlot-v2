"""Build the existing generated protocol command from admitted host records only."""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from uuid import UUID, uuid4

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, ValidationError
from sqlalchemy import select

from plotlot.api.workspace_admission import WorkspaceAdmission
from plotlot.protocol.base import canonical_sha256
from plotlot.protocol.commands import (
    AcquisitionProfileV1,
    OpportunityCommandV1,
    OpportunitySubjectV1,
)
from plotlot.protocol.contexts import ActorContextV1, PlotLotHostContextV1
from plotlot.protocol.idempotency import command_sha256
from plotlot.storage.models import Analysis, Project, Site


class Intent(BaseModel):
    model_config = ConfigDict(frozen=True)
    operation: str = "initial-identity-screen.v1"
    tenant_id: str
    workspace_id: str
    analysis_id: str
    project_id: str
    actor_id: str
    opportunity: OpportunitySubjectV1
    profile: AcquisitionProfileV1


def tenant_id(admission: WorkspaceAdmission) -> str:
    return "tenant_" + sha256(admission.clerk_organization_id.encode()).hexdigest()


async def load_intent(admission: WorkspaceAdmission, analysis_id: UUID) -> Intent:
    workspace = admission.workspace_id
    record = (
        await admission.session.execute(
            select(Analysis.metadata_json, Site)
            .select_from(Analysis)
            .join(
                Project, (Project.id == Analysis.project_id) & (Project.workspace_id == workspace)
            )
            .join(
                Site,
                (Site.id == Analysis.site_id)
                & (Site.project_id == Project.id)
                & (Site.workspace_id == workspace),
            )
            .where(Analysis.id == str(analysis_id), Analysis.workspace_id == workspace)
            .with_for_update(read=True)
        )
    ).one_or_none()
    if record is None:
        raise HTTPException(404, "Analysis with linked project and site not found")
    metadata, site = record
    facts = site.facts_json
    error = HTTPException(
        422, "Complete the site's identity facts and analysis acquisition profile"
    )
    if not isinstance(metadata, dict) or not isinstance(facts, dict):
        raise error
    city = facts.get("municipality", facts.get("city"))
    county = facts.get("county")
    if not isinstance(city, str) or facts.get("city", city) != city or not isinstance(county, str):
        raise error
    try:
        subject = OpportunitySubjectV1.model_validate(
            {
                "external_id": site.id,
                "address": site.address.strip(),
                "county": county.strip().lower().replace(" ", "-"),
                "municipality": city.strip(),
                "development_program_id": metadata.get("development_program_id"),
                "parcel_id": site.parcel_id,
            },
            strict=True,
        )
        profile = AcquisitionProfileV1.model_validate(
            metadata.get("acquisition_profile"), strict=True
        )
    except ValidationError:
        raise error from None
    if not subject.development_program_id.strip() or (
        subject.parcel_id is not None and not subject.parcel_id.strip()
    ):
        raise error
    return Intent(
        tenant_id=tenant_id(admission),
        workspace_id=workspace,
        analysis_id=str(analysis_id),
        project_id=site.project_id,
        actor_id="user_" + sha256(admission.actor.user_id.encode()).hexdigest(),
        opportunity=subject,
        profile=profile,
    )


@dataclass(frozen=True, slots=True)
class NewScreen:
    command: OpportunityCommandV1
    project_id: str
    engine_run_id: UUID
    host_run_id: UUID
    request_id: UUID
    intent_sha256: str


def build_screen(intent: Intent, admission: WorkspaceAdmission, key: UUID) -> NewScreen:
    actor = admission.actor
    if not actor.token_reference:
        raise HTTPException(403, "Verified user token required")
    now = datetime.now(UTC)
    engine_run, host_run, request_id = uuid4(), uuid4(), uuid4()
    host = PlotLotHostContextV1(
        protocol_version="plotlot-byright.v1",
        tenant_id=intent.tenant_id,
        workspace_id="workspace_" + intent.workspace_id,
        host_analysis_id="analysis_" + intent.analysis_id,
        host_run_id="hostrun_" + str(host_run),
        request_id="request_" + str(request_id),
        idempotency_key=str(key),
        request_sha256="0" * 64,
        submitted_at=now,
        deadline_at=now + timedelta(seconds=45),
    )
    command = OpportunityCommandV1(
        schema_version="OpportunityCommandV1",
        host=host,
        actor=ActorContextV1(
            actor_type="user",
            actor_id=intent.actor_id,
            tenant_id=intent.tenant_id,
            role=actor.role.value,
            capabilities=tuple(sorted(actor.capabilities)),
            verified_at=now,
            token_id=actor.token_reference,
        ),
        opportunity=intent.opportunity,
        acquisition_profile=intent.profile,
        requested_fact_families=("property-identity",),
    )
    signed_host = host.model_copy(update={"request_sha256": command_sha256(command)})
    return NewScreen(
        command.model_copy(update={"host": signed_host}),
        intent.project_id,
        engine_run,
        host_run,
        request_id,
        canonical_sha256(intent),
    )
