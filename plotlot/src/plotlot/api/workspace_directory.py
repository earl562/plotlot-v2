"""Read-only discovery from a verified Clerk identity, never a caller-supplied scope."""

from uuid import UUID

from fastapi import APIRouter, HTTPException, Request, Response

from plotlot.api import auth
from plotlot.api.workspace_admission import WorkspaceAdmission, bounded_listing
from plotlot.storage.db import get_session
from plotlot.storage.workspace_directory import (
    AnalysisOptions,
    DirectoryChanged,
    WorkspaceOptions,
    analysis_options,
    workspace_options,
)

router = APIRouter()
_PRIVATE = {"Cache-Control": "private, no-store"}


def _invalid() -> HTTPException:
    return HTTPException(422, "Invalid selection parameters", headers=_PRIVATE)


def _only(request: Request, allowed: set[str]) -> None:
    keys = [k for k, _ in request.query_params.multi_items()]
    if not set(keys) <= allowed or len(set(keys)) != len(keys):
        raise _invalid()


def _uuid(request: Request, key: str) -> UUID | None:
    value = request.query_params.get(key)
    if value is None:
        return None
    try:
        parsed = UUID(value)
    except ValueError:
        raise _invalid() from None
    if str(parsed) != value:
        raise _invalid()
    return parsed


async def _confirm_identity(
    request: Request, subject: str, org: str, reference: str | None
) -> None:
    fresh = await auth.authenticate_request(request, auth._configured_verifier())
    if fresh is None:
        raise HTTPException(
            401, "Authentication required", headers={**_PRIVATE, "WWW-Authenticate": "Bearer"}
        )
    if not reference or (fresh.user_id, fresh.tenant_id, fresh.token_reference) != (
        subject,
        org,
        reference,
    ):
        raise HTTPException(403, "Verified identity changed", headers=_PRIVATE)


@router.get("/me/workspace-options")
async def list_workspace_options(request: Request, response: Response) -> WorkspaceOptions:
    # This route cannot use workspace admission: there is no chosen workspace yet.
    actor = await auth.authenticate_request(request, auth._configured_verifier())
    if actor is None:
        raise HTTPException(
            401, "Authentication required", headers={**_PRIVATE, "WWW-Authenticate": "Bearer"}
        )
    if not actor.tenant_id or not actor.tenant_id.strip() or not actor.user_id.strip():
        raise HTTPException(403, "Active organization required", headers=_PRIVATE)
    _only(request, {"after"})
    after = _uuid(request, "after")
    response.headers.update(_PRIVATE)
    async with await get_session() as session, session.begin(), bounded_listing(session):
        try:
            options = await workspace_options(session, actor, after)
        except DirectoryChanged:
            raise HTTPException(
                409, "Workspace grants changed; refresh options", headers=_PRIVATE
            ) from None
        await _confirm_identity(request, actor.user_id, actor.tenant_id, actor.token_reference)
        return options


async def list_analysis_options(
    request: Request, response: Response, admission: WorkspaceAdmission
) -> AnalysisOptions:
    _only(request, {"view", "workspace_id", "after", "analysis_id"})
    if (
        request.query_params.get("view") != "identity-picker"
        or _uuid(request, "workspace_id") is None
    ):
        raise _invalid()
    after, exact = _uuid(request, "after"), _uuid(request, "analysis_id")
    if after is not None and exact is not None:
        raise _invalid()
    response.headers.update(_PRIVATE)
    options = await analysis_options(
        admission.session, admission.workspace_id, admission.actor, after, exact
    )
    await _confirm_identity(
        request,
        admission.actor.user_id,
        admission.clerk_organization_id,
        admission.actor.token_reference,
    )
    return options
