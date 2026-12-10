"""Dated offline map evidence for the exact parcel linked to an admitted analysis."""

import asyncio
import re
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from threading import BoundedSemaphore
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select

from plotlot.api.identity_screen import screen_admission
from plotlot.api.workspace_admission import WorkspaceAdmission
from plotlot.config import settings
from plotlot.ingestion.mecklenburg_snapshot import ParcelMap, SnapshotUnavailable, read_parcel_map
from plotlot.storage.models import Analysis, Project, Site

router = APIRouter()
_WORKERS = 2
_POOL = ThreadPoolExecutor(max_workers=_WORKERS, thread_name_prefix="parcel-map")
_SLOTS = BoundedSemaphore(_WORKERS)
_READ_TIMEOUT = 10
_NOT_FOUND = "Parcel map evidence unavailable"


@dataclass(frozen=True, slots=True)
class MapSubject:
    project: str
    site: str
    pid: str


async def map_subject(admission: WorkspaceAdmission, analysis_id: UUID) -> MapSubject:
    workspace = admission.workspace_id
    row = (
        await admission.session.execute(
            select(
                Project.id,
                Site.id,
                Site.parcel_id,
                Site.facts_json["county"].as_string(),
                Site.facts_json["state"].as_string(),
            )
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
    if row is None:
        raise HTTPException(404, _NOT_FOUND)
    project, site, pid, county, state = row
    if not isinstance(county, str) or county.strip().lower() != "mecklenburg":
        raise HTTPException(404, _NOT_FOUND)
    if not isinstance(state, str) or state.strip().lower() not in {"nc", "north carolina"}:
        raise HTTPException(404, _NOT_FOUND)
    if not isinstance(pid, str) or not re.fullmatch(r"[0-9]{8}", pid):
        raise HTTPException(404, _NOT_FOUND)
    return MapSubject(project, site, pid)


async def _lookup(directory: Path, pid: str) -> ParcelMap | None:
    slots = _SLOTS
    if not slots.acquire(blocking=False):
        raise HTTPException(503, "Parcel map temporarily unavailable")
    try:
        future = _POOL.submit(read_parcel_map, directory, pid)
    except BaseException:
        slots.release()
        raise
    # A timed out or disconnected request cannot cancel a running file read. Its
    # slot stays occupied until the actual worker exits; no unbounded queue forms.
    future.add_done_callback(lambda _: slots.release())
    try:
        return await asyncio.wait_for(asyncio.wrap_future(future), timeout=_READ_TIMEOUT)
    except (SnapshotUnavailable, TimeoutError):
        raise HTTPException(503, "Parcel map temporarily unavailable") from None


@router.get("/analyses/{analysis_id}/parcel-map")
async def read_analysis_parcel_map(
    analysis_id: UUID,
    request: Request,
    admission: Annotated[WorkspaceAdmission, Depends(screen_admission)],
) -> ParcelMap:
    subject = await map_subject(admission, analysis_id)
    await admission.session.commit()  # no grant or subject locks span file I/O
    request.state.parcel_map_subject = subject
    directory = settings.mecklenburg_gis_directory
    if not directory:
        raise HTTPException(503, "Parcel map temporarily unavailable")
    result = await _lookup(Path(directory), subject.pid)
    if result is None:
        raise HTTPException(404, _NOT_FOUND)
    if result.parcel_id != subject.pid:
        raise HTTPException(503, "Parcel map temporarily unavailable")
    return result
