"""Agent loop tests: a scripted fake model plus the real MCP tools on the sample backend."""

import json
from types import SimpleNamespace

from mcp import Client

from drivepulse.chat.agent import LIMIT_MESSAGE, run_agent
from drivepulse.mcp.backends import SampleBackend
from drivepulse.mcp.server import build_server


def text(content):
    return SimpleNamespace(type="text", text=content)


def tool_use(call_id, name, **arguments):
    return SimpleNamespace(type="tool_use", id=call_id, name=name, input=arguments)


def reply(*blocks, stop_reason=None, tokens=(10, 5)):
    if stop_reason is None:
        stop_reason = "tool_use" if any(b.type == "tool_use" for b in blocks) else "end_turn"
    return SimpleNamespace(
        content=list(blocks),
        stop_reason=stop_reason,
        usage=SimpleNamespace(input_tokens=tokens[0], output_tokens=tokens[1]),
    )


class FakeClient:
    """Returns scripted replies and records the requests it receives."""

    def __init__(self, *replies):
        self._replies = list(replies)
        self.requests = []
        self.messages = SimpleNamespace(create=self._create)

    def _create(self, **request):
        self.requests.append({**request, "messages": list(request["messages"])})
        return self._replies.pop(0)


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
    }
    assert all(t["description"] and t["input_schema"] for t in request["tools"])
    assert "uncalibrated" in request["system"]


async def test_assistant_turn_is_echoed_back_unchanged():
    first = reply(text("Let me check."), tool_use("t1", "get_model_performance"))
    fake = FakeClient(first, reply(text("done")))
    await ask(fake)

    echoed = fake.requests[1]["messages"][1]
    assert echoed == {"role": "assistant", "content": first.content}
