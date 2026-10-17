"""Agent loop: lets the model call the MCP investigation tools until it can answer."""

import asyncio
from dataclasses import dataclass, field
from typing import Any

from drivepulse.chat.prompts import SYSTEM_PROMPT

DEFAULT_MAX_TOOL_CALLS = 8
LIMIT_MESSAGE = (
    "Tool call limit reached for this question. Answer with the evidence already "
    "retrieved and say what is missing."
)

LIMIT_FALLBACK = (
    "The investigation stopped because it reached its tool-call limit. "
    "A final answer could not be completed, and the available evidence may be incomplete."
)


@dataclass
class ToolCall:
    name: str
    arguments: dict[str, Any]
    result: str
    is_error: bool = False


@dataclass
class AgentResult:
    answer: str
    tool_calls: list[ToolCall] = field(default_factory=list)
    stop_reason: str = "end_turn"  # "end_turn", "max_tool_calls" or the model's own reason
    limit_reached: bool = False
    model_calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0


def anthropic_tools(listed_tools) -> list[dict[str, Any]]:
    """Convert MCP tool definitions to the Anthropic tool format."""
    return [
        {"name": tool.name, "description": tool.description, "input_schema": tool.input_schema}
        for tool in listed_tools
    ]


def _text_of(blocks) -> str:
    return "".join(block.text for block in blocks if getattr(block, "type", None) == "text")


async def _call_tool(mcp_client, name: str, arguments: dict[str, Any]) -> ToolCall:
    try:
        result = await mcp_client.call_tool(name, arguments)
    except Exception as error:  # unknown tool, protocol failure: report to the model
        return ToolCall(name, arguments, f"Error: {error}", is_error=True)
    text = "\n".join(c.text for c in result.content if hasattr(c, "text"))
    return ToolCall(name, arguments, text, is_error=bool(result.is_error))


async def run_agent(
    question: str,
    *,
    client,
    mcp_client,
    model: str,
    max_tokens: int = 16000,
    effort: str = "medium",
    system: str = SYSTEM_PROMPT,
    max_tool_calls: int = DEFAULT_MAX_TOOL_CALLS,
) -> AgentResult:
    """Answer one question. `client` is an Anthropic client; `mcp_client` a connected MCP client."""
    tools = anthropic_tools((await mcp_client.list_tools()).tools)
    messages: list[dict[str, Any]] = [{"role": "user", "content": question}]
    result = AgentResult(answer="")
    limit_hit = False

    while True:
        response = await asyncio.to_thread(
            client.messages.create,
            model=model,
            max_tokens=max_tokens,
            system=system,
            tools=tools,
            messages=messages,
            output_config={"effort": effort},
        )
        result.model_calls += 1
        result.input_tokens += response.usage.input_tokens
        result.output_tokens += response.usage.output_tokens

        answer = _text_of(response.content)
        if limit_hit and not answer.strip():
            answer = LIMIT_FALLBACK

        requested = [block for block in response.content if block.type == "tool_use"]
        if response.stop_reason != "tool_use" or not requested:
            result.answer = answer
            result.stop_reason = response.stop_reason
            return result
        if limit_hit:  # still asking for tools after being told the limit was reached
            result.limit_reached = True
            result.answer = answer
            result.stop_reason = "max_tool_calls"
            return result

        # Echo the full assistant turn (including any thinking blocks) back unchanged.
        messages.append({"role": "assistant", "content": response.content})
        over_limit = len(result.tool_calls) + len(requested) > max_tool_calls
        tool_results = []
        for block in requested:
            if over_limit:
                outcome = ToolCall(block.name, dict(block.input), LIMIT_MESSAGE, is_error=True)
                limit_hit = True
                result.limit_reached = True
            else:
                outcome = await _call_tool(mcp_client, block.name, dict(block.input))
                result.tool_calls.append(outcome)
            tool_results.append(
                {
                    "type": "tool_result",
                    "tool_use_id": block.id,
                    "content": outcome.result,
                    "is_error": outcome.is_error,
                }
            )
        # All results for one assistant turn go back in a single user message.
        messages.append({"role": "user", "content": tool_results})
