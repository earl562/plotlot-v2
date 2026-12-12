import pytest

from plotlot.api import main
from plotlot.api.middleware import RateLimiter


@pytest.mark.parametrize("path", ["/api/v1/analyze/stream", "/api/v1/chat", "/api/v1/screen"])
async def test_rate_limit_returns_retryable_response_before_analysis(client, monkeypatch, path):
    monkeypatch.setattr(main, "rate_limiter", RateLimiter(max_requests=1, window_seconds=60))
    # Invalid requests exercise the middleware without invoking providers.
    first = await client.post(path, json={})
    assert first.status_code == 422
    limited = await client.post(path, json={})
    assert limited.status_code == 429
    assert 0 < int(limited.headers["Retry-After"]) <= 61
    assert "Rate limit exceeded" in limited.json()["detail"]
