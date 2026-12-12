"""Unit-test fixtures for FastAPI endpoints."""

import pytest
from httpx import ASGITransport, AsyncClient

from plotlot.api.main import app


@pytest.fixture
def transport():
    return ASGITransport(app=app)


@pytest.fixture
async def client(transport):
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac


@pytest.fixture(autouse=True)
def isolate_request_budget(monkeypatch):
    """Each test gets a fresh window. Requests within a test share its real limit."""
    from plotlot.api import main
    from plotlot.api.middleware import RateLimiter

    monkeypatch.setattr(main, "rate_limiter", RateLimiter())
