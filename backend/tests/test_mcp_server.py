"""Protocol-level tests: talk to the server through an in-process MCP client."""

import json

import pytest
from mcp import Client

from drivepulse.mcp.backends import SampleBackend
from drivepulse.mcp.server import build_server

EXPECTED_TOOLS = {
    "search_knowledge",
    "get_prediction",
    "explain_prediction",
    "get_smart_history",
    "get_model_performance",
    "get_drive_evidence",
    "get_model_features",
    "find_drives",
}


@pytest.fixture
def server():
    return build_server(SampleBackend())


async def test_server_lists_expected_tools_with_descriptions(server):
    async with Client(server) as client:
        listed = await client.list_tools()
    assert {tool.name for tool in listed.tools} == EXPECTED_TOOLS
    assert all(tool.description for tool in listed.tools)


async def test_prediction_tool_call_returns_structured_result(server):
    async with Client(server) as client:
        result = await client.call_tool(
            "get_prediction", {"drive_id": "SAMPLE-FAILING-1"}
        )
    assert not result.is_error
    payload = result.structured_content or json.loads(result.content[0].text)
    assert payload["found"] is True
    assert payload["uncalibrated_score"] == 0.91
    assert "risk_score" not in payload and "flagged" not in payload


async def test_out_of_range_argument_error_names_the_problem(server):
    async with Client(server) as client:
        result = await client.call_tool(
            "search_knowledge", {"query": "smart", "top_k": 50}
        )
    assert result.is_error
    assert "top_k must be between 1 and 10" in result.content[0].text


async def test_invalid_date_error_names_the_expected_format(server):
    async with Client(server) as client:
        result = await client.call_tool(
            "get_prediction", {"drive_id": "SAMPLE-FAILING-1", "date": "31/01/2025"}
        )
    assert result.is_error
    assert "YYYY-MM-DD" in result.content[0].text


async def test_search_description_distinguishes_empty_search_from_absent_documents(server):
    async with Client(server) as client:
        tools = (await client.list_tools()).tools
    description = next(t.description for t in tools if t.name == "search_knowledge")
    assert "not that no documentation exists" in description
    assert "directly support the requested fact" in description
