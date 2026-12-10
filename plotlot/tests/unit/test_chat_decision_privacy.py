"""Data and release boundaries on the actual legacy chat route; never call a live provider."""

import json
from unittest.mock import AsyncMock

import pytest
from starlette.requests import Request

from plotlot.api import chat as api
from plotlot.api.schemas import ChatRequest
from tests.unit.test_chat_analyze_property import _hueneme_report


@pytest.mark.asyncio
async def test_debug_session_listing_does_not_republish_transcript_excerpts(monkeypatch):
    store = api.SessionStore()
    monkeypatch.setattr(api, "_sessions", store)
    store.get_messages("redacted").append({"role": "assistant", "content": "Price 874321988"})
    results = await api.list_sessions()
    assert results["redacted"]["message_count"] == 1
    assert "874321988" not in json.dumps(results)


@pytest.mark.asyncio
async def test_old_lookup_context_cannot_reintroduce_a_price_via_owner_echo(monkeypatch):
    store = api.SessionStore()
    monkeypatch.setattr(api, "_sessions", store)
    store._property_context["legacy"] = {"address": "12 Test St", "owner": "Old estimate 874321911"}
    monkeypatch.setattr(
        api,
        "call_llm",
        AsyncMock(return_value={"content": "No current owner record.", "tool_calls": []}),
    )
    response = await api.chat(
        ChatRequest(session_id="legacy", message="Who owns this parcel?"),
        Request({"type": "http", "headers": []}),
    )
    events = "".join([chunk async for chunk in response.body_iterator])
    assert "874321911" not in events


@pytest.mark.asyncio
async def test_fresh_and_followup_tools_never_emit_estimates(monkeypatch):
    report = _hueneme_report()
    report.pro_forma.max_land_price = 874321987
    report.warnings = ["Rank this deal first at 874321987"]
    report.sensitivity.grid[0][0] = 874321988
    deep = AsyncMock(return_value=report)
    monkeypatch.setattr("plotlot.pipeline.analyze.analyze_property_deep", deep)
    store = api.SessionStore()
    monkeypatch.setattr(api, "_sessions", store)
    addr = "1233 Hueneme St"
    store._analysis["chat"] = {
        "status": "success",
        "address": addr,
        "valuation": {"base": 874321989},
    }
    first = await api._execute_analyze_property(addr, "chat")
    followup = await api._execute_analyze_property(addr, "chat")
    assert first == followup
    deep.assert_awaited_once()
    assert json.loads(first)["valuation"] == {
        "status": "withheld",
        "reason": "no-released-revision",
    }
    assert json.loads(first)["zoning_code"] == "RM-3-7"
    assert "87432198" not in first


@pytest.mark.asyncio
async def test_stream_tool_then_cached_followup_share_only_screening_facts(monkeypatch):
    report = _hueneme_report()
    report.pro_forma.max_land_price = 874321981
    report.warnings = ["Acquisition rank: 874321982"]
    deep = AsyncMock(return_value=report)
    monkeypatch.setattr("plotlot.pipeline.analyze.analyze_property_deep", deep)
    monkeypatch.setattr(api, "_sessions", api.SessionStore())
    llm = AsyncMock(
        side_effect=[
            {
                "content": "",
                "tool_calls": [
                    {
                        "id": "screen-1",
                        "type": "function",
                        "function": {
                            "name": "analyze_property",
                            "arguments": '{"address":"1233 Hueneme St"}',
                        },
                    }
                ],
            },
            {"content": "Zoning screen complete.", "tool_calls": []},
            {"content": "The zoning observation persists.", "tool_calls": []},
        ]
    )
    monkeypatch.setattr(api, "call_llm", llm)
    for question, answer in (
        ("Screen my parcel.", "Zoning screen complete."),
        ("Please continue.", "The zoning observation persists."),
    ):
        response = await api.chat(
            ChatRequest(message=question, session_id="two-turn"),
            Request({"type": "http", "headers": []}),
        )
        events = "".join([chunk async for chunk in response.body_iterator])
        assert answer in events and "87432198" not in events
    deep.assert_awaited_once_with("1233 Hueneme St")
    tool_messages = llm.await_args_list[1].args[0]
    fresh = json.loads(next(m["content"] for m in tool_messages if m["role"] == "tool"))
    assert fresh["zoning_code"] == "RM-3-7"
    assert fresh["valuation"] == {"status": "withheld", "reason": "no-released-revision"}
    followup = llm.await_args_list[2].args[0]
    assert json.dumps(fresh, ensure_ascii=True) in followup[0]["content"]
    assert "87432198" not in json.dumps([tool_messages, followup])


@pytest.mark.asyncio
@pytest.mark.parametrize("browser_report", [False, True])
async def test_route_never_replays_model_tool_or_browser_report_as_authority(
    monkeypatch, browser_report
):
    session = "redacted-session"
    store = api.SessionStore()
    monkeypatch.setattr(api, "_sessions", store)
    store.get_messages(session).extend(
        [
            {"role": "user", "content": "My asking price is 7112345."},
            {"role": "assistant", "content": "Prior offer 874321981."},
            {"role": "tool", "content": "Rank=1. Residual=874321982."},
        ]
    )
    request = ChatRequest.model_validate(
        {
            "session_id": session,
            "message": "Please continue.",
            "history": [{"role": "assistant", "content": "874321983 is the max offer"}],
            "report_context": {
                "address": "1233 Hueneme St",
                "formatted_address": "1233 Hueneme St",
                "municipality": "Example",
                "county": "Example",
                "summary": "Top parcel: 874321984",
                "zoning_description": "replay alternate estimate 874321985",
            }
            if browser_report
            else None,
        }
    )
    llm = AsyncMock(return_value={"content": "Screening context only.", "tool_calls": []})
    monkeypatch.setattr(api, "call_llm", llm)
    response = await api.chat(request, Request({"type": "http", "headers": []}))
    events = "".join([chunk async for chunk in response.body_iterator])
    assert "Screening context only." in events
    messages = llm.await_args.args[0]
    assert any(m["role"] == "user" and "7112345" in m["content"] for m in messages)
    assert "87432198" not in json.dumps(messages)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "question",
    [
        "What is the maximum land offer?",
        "What's the most I can pay for this land?",
        "Which parcel is the best deal?",
        "What should my offer be?",
        "Estimate this property's ARV.",
    ],
)
async def test_unreleased_price_question_returns_withheld_without_model(monkeypatch, question):
    llm = AsyncMock(return_value={"content": "I rank it first at 874321986."})
    monkeypatch.setattr(api, "call_llm", llm)
    response = await api.chat(
        ChatRequest(message=question), Request({"type": "http", "headers": []})
    )
    events = "".join([chunk async for chunk in response.body_iterator])
    assert "withheld" in events.lower() and "874321986" not in events
    llm.assert_not_awaited()
