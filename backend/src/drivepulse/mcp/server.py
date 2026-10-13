"""MCP server wiring. Tool logic lives in `tools.py`."""

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from drivepulse.mcp import tools
from drivepulse.mcp.backends import ToolBackend
from drivepulse.mcp.schemas import (
    FailurePrediction,
    KnowledgeSearchResult,
    ModelPerformance,
    PredictionExplanation,
    SmartHistory,
)


def _reported(call, *args):
    """Run a tool, passing invalid-input messages to the model instead of a generic error."""
    try:
        return call(*args)
    except ValueError as error:
        raise ToolError(str(error)) from error


def build_server(backend: ToolBackend) -> MCPServer:
    server = MCPServer(
        "drivepulse",
        instructions=(
            "Read-only tools for investigating HDD health. Keep model estimates, "
            "observed telemetry and retrieved documents distinct in answers, and "
            "state when evidence is missing."
        ),
    )

    @server.tool()
    def search_knowledge(query: str, top_k: int = 5) -> KnowledgeSearchResult:
        """Search reference documents (SMART attribute docs, Backblaze docs, model
        documentation) for passages about a concept. Use for questions about what
        something means, not for a specific drive's data. If no_relevant_results is
        true, the documents do not cover the question. Max top_k is 10."""
        return _reported(tools.search_knowledge, backend, query, top_k)

    @server.tool()
    def get_prediction(drive_id: str, date: str | None = None) -> FailurePrediction:
        """Read a stored seven-day prediction; never trigger inference. The score is
        uncalibrated, not a failure probability or physical diagnosis. A threshold
        crossing differs from an emitted research alert after cooldown; null emitted
        flags mean state is unknown. Research flags are not maintenance recommendations.
        drive_id is the stable stored asset ID; date is ISO (YYYY-MM-DD). In PostgreSQL
        mode omit date for the configured historical context date. Sample mode serves
        labelled samples using legacy risk_score/flagged fields."""
        return _reported(tools.get_prediction, backend, drive_id, date)

    @server.tool()
    def explain_prediction(
        drive_id: str, date: str | None = None, top_n: int = 5
    ) -> PredictionExplanation:
        """Get the features that contributed most to a drive's risk prediction (SHAP).
        Describes the model's reasoning only, not physical failure causes. Max top_n
        is 15."""
        return _reported(tools.explain_prediction, backend, drive_id, date, top_n)

    @server.tool()
    def get_smart_history(
        drive_id: str, attributes: list[int], days: int = 30
    ) -> SmartHistory:
        """Get observed SMART telemetry for one drive over recent days. attributes are
        SMART attribute IDs (for example 5, 187); at most 10. Max days is 90."""
        return _reported(tools.get_smart_history, backend, drive_id, attributes, days)

    @server.tool()
    def get_model_performance(drive_model: str | None = None) -> ModelPerformance:
        """Get the predictive model's prediction horizon, decision threshold, evaluation
        metrics and known limitations. Use to judge how far a prediction can be
        trusted."""
        return _reported(tools.get_model_performance, backend, drive_model)

    return server
