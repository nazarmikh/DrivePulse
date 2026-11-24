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
    provider=None,
    initial_messages=None,
    on_text=None,
    on_tool=None,
    on_text_reset=None,
    on_usage=None,
    before_call=None,
    tool_arguments=None,
    output_budget: int | None = None,
) -> AgentResult:
    """Answer one question. `client` is an Anthropic client; `mcp_client` a connected MCP client."""
    if output_budget is not None and output_budget <= 0:
        raise ValueError("output_budget must be positive")
    tools = anthropic_tools((await mcp_client.list_tools()).tools)
    messages: list[dict[str, Any]] = list(initial_messages) if initial_messages is not None else [{"role": "user", "content": question}]
    result = AgentResult(answer="")
    limit_hit = False

    while True:
        remaining = max_tokens if output_budget is None else min(max_tokens, output_budget - result.output_tokens)
        if remaining <= 0:
            result.stop_reason = "output_token_limit"
            result.limit_reached = True
            return result
        if before_call is not None:
            before_call(messages, tools, system)
        request = dict(model=model, max_tokens=remaining, system=system, tools=tools,
                       messages=messages, output_config={"effort": effort})
        if provider is None:
            response = await asyncio.to_thread(client.messages.create, **request)
        else:
            response = await provider.generate(request, on_text)
        result.model_calls += 1
        result.input_tokens += response.usage.input_tokens
        result.output_tokens += response.usage.output_tokens

        if on_usage is not None:
            await on_usage(result)
        answer = _text_of(response.content)
        # Provider output usage includes reasoning; visible text is not an accounting proxy.
        # A completed answer at the boundary is still complete. Otherwise stop before
        # executing further tools or requesting another response without an allowance.
        if output_budget is not None and result.output_tokens >= output_budget and response.stop_reason != "end_turn":
            result.answer = answer
            result.stop_reason = "output_token_limit"
            result.limit_reached = True
            return result
        if limit_hit and not answer.strip():
            answer = LIMIT_FALLBACK
            if on_text is not None:
                await on_text(answer)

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

        if answer and on_text_reset is not None:
            await on_text_reset()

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
                arguments = dict(block.input)
                try:
                    if tool_arguments is not None:
                        arguments = tool_arguments(block.name, arguments)
                except ValueError as error:
                    outcome = ToolCall(block.name, arguments, str(error), is_error=True)
                else:
                    outcome = await _call_tool(mcp_client, block.name, arguments)
                result.tool_calls.append(outcome)
                if on_tool is not None:
                    await on_tool(outcome)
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
