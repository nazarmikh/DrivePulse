"""Agent loop tests: a scripted fake model plus the real MCP tools on the sample backend."""

import json
import pytest
from mcp import Client

from drivepulse.chat.agent import LIMIT_MESSAGE, run_agent
from drivepulse.mcp.backends import SampleBackend
from drivepulse.mcp.server import build_server
from fakes import FakeClient, reply, text, tool_use


async def ask(fake, **options):
    """Run one question against the real MCP tools (sample backend) with a scripted model."""
    async with Client(build_server(SampleBackend())) as mcp_client:
        return await run_agent(
            "question", client=fake, mcp_client=mcp_client, model="test-model", **options
        )


async def test_answers_without_tools():
    fake = FakeClient(reply(text("I can help investigate drives.")))
    result = await ask(fake)
    assert result.answer == "I can help investigate drives."
    assert result.tool_calls == []
    assert result.stop_reason == "end_turn"
    assert not result.limit_reached


async def test_calls_a_tool_and_returns_its_result_to_the_model():
    fake = FakeClient(
        reply(tool_use("t1", "get_prediction", drive_id="SAMPLE-FAILING-1")),
        reply(text("The drive was flagged.")),
    )
    result = await ask(fake)

    assert result.answer == "The drive was flagged."
    assert [(c.name, c.arguments) for c in result.tool_calls] == [
        ("get_prediction", {"drive_id": "SAMPLE-FAILING-1"})
    ]
    assert json.loads(result.tool_calls[0].result)["found"] is True
    follow_up = fake.requests[1]["messages"][-1]
    assert follow_up["role"] == "user"
    assert follow_up["content"][0]["tool_use_id"] == "t1"
    assert follow_up["content"][0]["is_error"] is False


async def test_parallel_tool_calls_return_in_one_message():
    fake = FakeClient(
        reply(
            tool_use("a", "get_prediction", drive_id="SAMPLE-HEALTHY-1"),
            tool_use("b", "get_prediction", drive_id="SAMPLE-FAILING-1"),
        ),
        reply(text("done")),
    )
    result = await ask(fake)

    assert len(result.tool_calls) == 2
    last = fake.requests[1]["messages"][-1]
    assert [r["tool_use_id"] for r in last["content"]] == ["a", "b"]


async def test_tool_errors_are_reported_to_the_model_not_raised():
    fake = FakeClient(
        reply(tool_use("t1", "get_prediction", drive_id="SAMPLE-FAILING-1", date="31/01/2025")),
        reply(text("That date format is invalid.")),
    )
    result = await ask(fake)

    assert result.tool_calls[0].is_error
    assert "YYYY-MM-DD" in result.tool_calls[0].result
    assert fake.requests[1]["messages"][-1]["content"][0]["is_error"] is True
    assert result.answer == "That date format is invalid."


async def test_unknown_tool_is_reported_as_an_error():
    fake = FakeClient(
        reply(tool_use("t1", "list_risky_drives")),
        reply(text("I cannot list drives.")),
    )
    result = await ask(fake)

    assert result.tool_calls[0].is_error
    assert result.answer == "I cannot list drives."


async def test_tool_call_limit_stops_a_runaway_loop():
    def call(n):
        return reply(tool_use(f"t{n}", "get_model_performance"))

    fake = FakeClient(call(1), call(2), call(3), call(4), call(5))
    result = await ask(fake, max_tool_calls=2)

    assert len(result.tool_calls) == 2
    assert result.limit_reached
    assert result.stop_reason == "max_tool_calls"
    assert result.model_calls == 4  # two executed, one refused, one still asking
    refused = fake.requests[3]["messages"][-1]["content"][0]
    assert refused["content"] == LIMIT_MESSAGE and refused["is_error"]


async def test_model_can_still_answer_after_the_limit_is_reached():
    fake = FakeClient(
        reply(tool_use("t1", "get_model_performance")),
        reply(tool_use("t2", "get_model_performance")),
        reply(text("Based on what I have, the evidence is limited.")),
    )
    result = await ask(fake, max_tool_calls=1)

    assert len(result.tool_calls) == 1
    assert result.limit_reached
    assert result.answer == "Based on what I have, the evidence is limited."


async def test_usage_is_summed_across_model_calls():
    fake = FakeClient(
        reply(tool_use("t1", "get_model_performance"), tokens=(100, 20)),
        reply(text("ok"), tokens=(150, 30)),
    )
    result = await ask(fake)

    assert (result.input_tokens, result.output_tokens, result.model_calls) == (250, 50, 2)


async def test_request_uses_configured_model_effort_tools_and_system_prompt():
    fake = FakeClient(reply(text("ok")))
    await ask(fake, effort="low", max_tokens=1234)

    request = fake.requests[0]
    assert request["model"] == "test-model"
    assert request["output_config"] == {"effort": "low"}
    assert request["max_tokens"] == 1234
    assert "temperature" not in request and "tool_choice" not in request
    assert {t["name"] for t in request["tools"]} == {
        "search_knowledge",
        "get_prediction",
        "explain_prediction",
        "get_smart_history",
        "get_drive_evidence",
        "get_model_performance",
        "get_model_features",
        "find_drives",
    }
    assert all(t["description"] and t["input_schema"] for t in request["tools"])
    assert "uncalibrated" in request["system"]


async def test_assistant_turn_is_echoed_back_unchanged():
    first = reply(text("Let me check."), tool_use("t1", "get_model_performance"))
    fake = FakeClient(first, reply(text("done")))
    await ask(fake)

    echoed = fake.requests[1]["messages"][1]
    assert echoed == {"role": "assistant", "content": first.content}


@pytest.mark.parametrize("continues_tools", [True, False])
@pytest.mark.parametrize("final_text", [None, " \n\t", "  Based on retrieved evidence, the investigation is incomplete.\n"])
async def test_tool_limit_final_answer_and_accounting(monkeypatch, continues_tools, final_text):
    executions = []
    original = SampleBackend.model_performance

    def counted(self, drive_model):
        executions.append(drive_model)
        return original(self, drive_model)

    monkeypatch.setattr(SampleBackend, "model_performance", counted)
    final_blocks = [] if final_text is None else [text(final_text)]
    if continues_tools:
        final_blocks.append(tool_use("t3", "get_model_performance"))
    fake = FakeClient(
        reply(tool_use("t1", "get_model_performance"), tokens=(101, 11)),
        reply(tool_use("t2", "get_model_performance"), tokens=(202, 22)),
        reply(*final_blocks, tokens=(303, 33)),
    )
    result = await ask(fake, max_tool_calls=1)

    if final_text and final_text.strip():
        assert result.answer == final_text  # Preserve valid text verbatim.
    else:
        assert result.answer == (
            "The investigation stopped because it reached its tool-call limit. "
            "A final answer could not be completed, and the available evidence may be incomplete."
        )
    assert executions == [None]  # Actual backend executions, not just recorded calls.
    assert len(result.tool_calls) == 1
    recorded = result.tool_calls[0]
    assert recorded.name == "get_model_performance" and recorded.arguments == {}
    assert json.loads(recorded.result)["found"] is True and not recorded.is_error
    assert result.limit_reached
    assert result.stop_reason == ("max_tool_calls" if continues_tools else "end_turn")
    assert (result.input_tokens, result.output_tokens, result.model_calls) == (606, 66, 3)
    assert len(fake.requests) == 3  # No extra model request for the fallback.
    refused = fake.requests[2]["messages"][-1]["content"]
    assert refused == [{"type": "tool_result", "tool_use_id": "t2", "content": LIMIT_MESSAGE, "is_error": True}]


async def test_optional_output_budget_counts_reported_usage_across_tool_rounds():
    fake = FakeClient(reply(tool_use('a','get_model_performance'),tokens=(10,7)),
                      reply(tool_use('b','get_model_performance'),tokens=(10,8)),
                      reply(text('done'),tokens=(10,5)))
    result = await ask(fake, max_tokens=20, output_budget=20)
    assert [r['max_tokens'] for r in fake.requests] == [20,13,5]
    assert result.output_tokens==20 and result.model_calls==3
    assert result.stop_reason=='end_turn' and not result.limit_reached


async def test_agent_without_cumulative_budget_retains_existing_per_call_allowance():
    fake = FakeClient(reply(tool_use('a','get_model_performance'),tokens=(10,7)),
                      reply(text('done'),tokens=(10,8)))
    result = await ask(fake, max_tokens=10)
    assert [r['max_tokens'] for r in fake.requests] == [10,10]
    assert result.output_tokens==15 and result.answer=='done'
