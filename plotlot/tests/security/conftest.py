"""Fixtures for the security suite, plus the guard for its database-backed half.

Most of these tests run in-process. Two modules --
``test_tenant_isolation`` and ``test_release_database_guard`` -- instead assert
things only a real PostgreSQL can prove: that row-level security actually DENIES
a cross-tenant read, and that the application role genuinely lacks the privilege
to forge or delete a release audit row. Neither can be demonstrated against a
mock, because the thing under test is the database's own enforcement.

They need the ephemeral storage stack on 127.0.0.1:55432 with the
``storage_admin`` and ``plotlot_app`` roles, which ``scripts/test/`` provisions
via Docker. Without it every one of them died with a raw connection refusal --
22 red tests that were not failures at all, which is precisely the condition that
teaches a reader to skim past red. They now skip, and say what to run.
"""

import socket
from hashlib import sha256

import pytest
from httpx import ASGITransport, AsyncClient

from plotlot.api.main import app
from plotlot.api.releases import get_release_workflow
from plotlot.security.release import (
    InMemoryReleaseRepository,
    ReleaseRevision,
    ReleaseWorkflow,
)

#: Where scripts/test/start_storage_stack.sh publishes the fixture.
STORAGE_STACK_HOST = "127.0.0.1"
STORAGE_STACK_PORT = 55432


def storage_stack_available(timeout: float = 0.25) -> bool:
    """True when something is listening on the fixture's port.

    A TCP probe rather than a connection attempt: it costs a quarter second at
    collection time, needs no credentials, and cannot itself fail in a way that
    looks like a test failure. It deliberately does NOT verify the roles exist --
    a listening port with the wrong schema should surface as a real error, not a
    silent skip that hides a broken fixture.
    """
    try:
        with socket.create_connection((STORAGE_STACK_HOST, STORAGE_STACK_PORT), timeout):
            return True
    except OSError:
        return False


requires_storage_stack = pytest.mark.skipif(
    not storage_stack_available(),
    reason=(
        f"needs the ephemeral storage stack on {STORAGE_STACK_HOST}:{STORAGE_STACK_PORT} "
        "(roles storage_admin / plotlot_app) -- start it with "
        "`scripts/test/start_storage_stack.sh --postgres` (requires Docker). "
        "These assert real PostgreSQL RLS and privilege enforcement, which no mock can."
    ),
)


@pytest.fixture
async def release_repository():
    repository = InMemoryReleaseRepository()
    await repository.save_revision(
        ReleaseRevision(
            tenant_id="tenant-a",
            analysis_id="analysis-self",
            revision_id="revision-self",
            revision_sha256=sha256(b"synthetic immutable revision").hexdigest(),
            is_clean=True,
        )
    )
    await repository.save_revision(
        ReleaseRevision(
            tenant_id="tenant-a",
            analysis_id="analysis-reviewed",
            revision_id="revision-reviewed",
            revision_sha256=sha256(b"another synthetic immutable revision").hexdigest(),
            is_clean=True,
        )
    )
    return repository


@pytest.fixture
async def client(release_repository):
    repository = release_repository
    workflow = ReleaseWorkflow(repository)

    def release_workflow_override() -> ReleaseWorkflow:
        return workflow

    app.dependency_overrides[get_release_workflow] = release_workflow_override
    transport = ASGITransport(app=app)
    try:
        async with AsyncClient(transport=transport, base_url="http://test") as http_client:
            yield http_client
    finally:
        app.dependency_overrides.pop(get_release_workflow, None)
