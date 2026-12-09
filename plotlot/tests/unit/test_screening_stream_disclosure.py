"""Read actual SSE frames over loopback; only the property analysis boundary is synthetic."""

import asyncio
import json
import socket

from httpx import AsyncClient
import pytest
import uvicorn

from plotlot.api.main import app
from plotlot.api import screening
from plotlot.config import settings
from plotlot.core.types import (
    DensityAnalysis,
    ExtractionVerification,
    LandProForma,
    PropertyRecord,
    ZoningReport,
)
from plotlot.pipeline import analyze

PRIVATE = "PRIVATE-STREAM-CITATION-73190462"
LOW, HIGH = 71_903_481, 92_608_753


@pytest.fixture
async def http(monkeypatch):
    monkeypatch.setattr(settings, "auth_enabled", False)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        server = uvicorn.Server(
            uvicorn.Config(app, lifespan="off", ws="none", access_log=False, log_config=None)
        )
        task = asyncio.create_task(server.serve(sockets=[sock]))
        try:
            async with asyncio.timeout(5):
                while not server.started:
                    if task.done():
                        await task
                    await asyncio.sleep(0.01)
            async with AsyncClient(
                base_url=f"http://127.0.0.1:{sock.getsockname()[1]}", trust_env=False
            ) as client:
                yield client
        finally:
            server.should_exit = True
            await asyncio.wait_for(task, 5)


def _report(address, value):
    return ZoningReport(
        address=address,
        formatted_address=PRIVATE,
        municipality="West Palm Beach",
        county="Palm Beach",
        state="FL",
        zoning_district="RM-2",
        property_record=PropertyRecord(
            lot_size_sqft=9200, lot_size_source="assessor", owner=PRIVATE
        ),
        density_analysis=DensityAnalysis(
            max_units=8, governing_constraint="density", constraints=[]
        ),
        extraction_verification=ExtractionVerification(
            overall="verified", offer_is_provisional=False
        ),
        pro_forma=LandProForma(max_land_price=value),
        warnings=[PRIVATE],
    )


def _frames(response):
    assert response.status_code == 200 and response.headers["content-type"].startswith(
        "text/event-stream"
    )
    frames = []
    for block in response.text.strip().split("\n\n"):
        name, data = block.split("\n")
        assert name.startswith("event: ") and data.startswith("data: ")
        frames.append((name[7:], json.loads(data[6:])))
    return frames


async def test_all_frames_withhold_price_errors_and_keep_input_order_under_cap(http, monkeypatch):
    prices = {"First parcel": LOW, "Second parcel": HIGH}
    calls = []

    async def analyze_fixture(address, *, with_comps):
        calls.append((address, with_comps))
        if address == "Unavailable parcel":
            raise ValueError(PRIVATE)
        return _report(address, prices[address])

    monkeypatch.setattr(analyze, "analyze_property_full", analyze_fixture)
    body = {
        "addresses": [*prices, "Unavailable parcel"],
        "min_lot_sqft": 9000,
        "min_units": 7,
        "max_results": 1,
        "concurrency": 1,
        "with_comps": True,
    }
    response = await http.post("/api/v1/screen", json=body)
    frames = _frames(response)
    assert [kind for kind, _ in frames] == [
        "start",
        "result",
        "result",
        "result",
        "summary",
        "done",
    ]
    assert not any(
        secret in response.text
        for secret in (
            str(LOW),
            str(HIGH),
            PRIVATE,
            '"score"',
            '"max_land_price"',
            '"offer_is_provisional"',
        )
    )
    assert [v for _, v in calls] == [False, False, False]
    rows = [data["result"] for kind, data in frames if kind == "result"]
    assert [row["address"] for row in rows] == body["addresses"]
    assert (
        rows[0]["lot_size_sqft"] == 9200
        and rows[0]["max_units"] == 8
        and rows[0]["zoning_district"] == "RM-2"
    )
    assert rows[0]["legal_capacity"] == "not-adjudicated"
    assert rows[-1] == {
        "address": "Unavailable parcel",
        "error": "property-unavailable",
        "status": "error",
    }
    summary = frames[-2][1]
    assert [r["address"] for r in summary["qualified"]] == ["First parcel"]
    assert summary["qualified_count"] == 1
    assert summary["valuation"] == {"status": "withheld", "reason": "no-released-revision"}
    prices["First parcel"], prices["Second parcel"] = HIGH, LOW
    assert _frames(await http.post("/api/v1/screen", json=body)) == frames
    uncapped = _frames(await http.post("/api/v1/screen", json={**body, "max_results": 0}))[-2][1]
    assert [r["address"] for r in uncapped["qualified"]] == ["First parcel", "Second parcel"]
    assert uncapped["qualified_count"] == 2
    print("Synthetic SSE wire (independent price swap produced identical frames):", response.text)


@pytest.mark.parametrize("floor", [0, 83_000_000])
async def test_acquisition_predicate_refused_without_dispatch(http, monkeypatch, floor):
    called = []

    async def analyze_fixture(address, **kwargs):
        called.append(address)
        return _report(address, HIGH)

    monkeypatch.setattr(analyze, "analyze_property_full", analyze_fixture)
    frames = _frames(
        await http.post("/api/v1/screen", json={"addresses": ["A"], "min_residual": floor})
    )
    assert [name for name, _ in frames] == ["start", "error", "done"] and called == []
    assert frames[1][1]["detail"] == "Acquisition-price filters require a released decision."


async def test_unknown_units_are_not_zero_and_nonprice_rejection_preserves_parcel_facts(
    http, monkeypatch
):
    async def analyze_fixture(address, **kwargs):
        report = _report(address, HIGH)
        report.extraction_verification = None
        return report

    monkeypatch.setattr(analyze, "analyze_property_full", analyze_fixture)
    frames = _frames(
        await http.post("/api/v1/screen", json={"addresses": ["Unknown capacity"], "min_units": 1})
    )
    row = frames[1][1]["result"]
    assert row["address"] == "Unknown capacity" and row["status"] == "rejected"
    assert row["max_units"] is None and row["verification"] == "unverified"
    assert row["zoning_district"] == "RM-2" and row["lot_size_sqft"] == 9200
    assert row["reasons"] == ["min_units-not-matched"]
    assert frames[2][1]["rejected"] == [row] and frames[2][1]["qualified"] == []


async def test_socket_disconnect_after_heartbeat_reaps_active_lookup_and_skips_queue(
    http, monkeypatch
):
    started, cancelled = asyncio.Event(), asyncio.Event()
    called = []

    async def active(address, **kwargs):
        called.append(address)
        started.set()
        try:
            await asyncio.Future()
        finally:
            cancelled.set()

    monkeypatch.setattr(analyze, "analyze_property_full", active)
    monkeypatch.setattr(screening, "_HEARTBEAT_SECONDS", 0.02)
    async with asyncio.timeout(3):
        async with http.stream(
            "POST", "/api/v1/screen", json={"addresses": ["Active", "Queued"], "concurrency": 1}
        ) as response:
            assert response.status_code == 200
            lines = response.aiter_lines()
            assert await anext(lines) == "event: start"
            await started.wait()
            async for line in lines:
                if line == "event: heartbeat":
                    assert json.loads((await anext(lines)).removeprefix("data: ")) == {
                        "completed": 0,
                        "total": 2,
                    }
                    break
        await cancelled.wait()
        assert called == ["Active"]


async def test_progress_precedes_slower_lookup_but_never_selects_first_to_finish(http, monkeypatch):
    slow_started, finish = asyncio.Event(), asyncio.Event()

    async def analyze_fixture(address, **kwargs):
        if address == "Slow first":
            slow_started.set()
            await finish.wait()
        else:
            await slow_started.wait()
        return _report(address, LOW if address == "Slow first" else HIGH)

    monkeypatch.setattr(analyze, "analyze_property_full", analyze_fixture)
    async with (
        asyncio.timeout(3),
        http.stream(
            "POST",
            "/api/v1/screen",
            json={"addresses": ["Slow first", "Fast second"], "max_results": 1, "concurrency": 2},
        ) as response,
    ):
        lines = response.aiter_lines()
        async for line in lines:
            if line == "event: result":
                progress = json.loads((await anext(lines)).removeprefix("data: "))
                assert progress["completed"] == 1 and progress["result"]["address"] == "Fast second"
                finish.set()
                break
        assert finish.is_set()
        async for line in lines:
            if line == "event: summary":
                summary = json.loads((await anext(lines)).removeprefix("data: "))
                assert [row["address"] for row in summary["qualified"]] == ["Slow first"]
                return
        pytest.fail("Missing terminal summary")


async def test_batch_failure_emits_only_generic_error_and_cancels_other_work(http, monkeypatch):
    active, cancelled = asyncio.Event(), asyncio.Event()

    async def fail_or_wait(address, criteria):
        if address == "Fault":
            await active.wait()
            raise RuntimeError(PRIVATE)
        active.set()
        try:
            await asyncio.Future()
        finally:
            cancelled.set()

    monkeypatch.setattr(screening, "screen_property_facts", fail_or_wait)
    async with asyncio.timeout(3):
        result = await http.post("/api/v1/screen", json={"addresses": ["Fault", "Waiting"]})
        assert _frames(result)[1:] == [
            ("error", {"detail": "Screening temporarily unavailable."}),
            ("done", {}),
        ]
        assert PRIVATE not in result.text and cancelled.is_set()


async def test_empty_batch_finishes_without_dispatch(http, monkeypatch):
    async def forbidden(*args, **kwargs):
        pytest.fail("Empty batch dispatched a lookup")

    monkeypatch.setattr(screening, "screen_property_facts", forbidden)
    frames = _frames(await http.post("/api/v1/screen", json={"addresses": []}))
    assert [kind for kind, _ in frames] == ["start", "summary", "done"]
    assert frames[1][1]["qualified"] == [] and frames[1][1]["total"] == 0
