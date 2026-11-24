"""MCP server wiring. Tool logic lives in `tools.py`."""

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from drivepulse.mcp import tools
from drivepulse.mcp.backends import ToolBackend
from drivepulse.mcp.schemas import (
    FailurePrediction,
    KnowledgeSearchResult,
    ModelFeatures,
    ModelPerformance,
    PredictionExplanation,
    SmartHistory,
    DriveEvidence,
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
    def search_knowledge(query: str, top_k: int = 5, drive_model: str | None = None) -> KnowledgeSearchResult:
        """Search the reviewed documentation (vendor manuals, SMART references, model and
        SHAP documentation) and return ranked passages with source ID, page, section and
        applicable hardware. drive_model (TOSHIBA MG07ACA14TA or TOSHIBA MG08ACA16TA)
        limits results to that hardware. top_k is 1 to 10. no_relevant_results means
        this bounded search found no supporting passage, not that no documentation exists.
        For a general hardware overview, search specifications. If a supported search is
        empty, try one more specific query within the remaining call budget. Returned
        passages must directly support the requested fact; related text is not enough."""
        return _reported(tools.search_knowledge, backend, query, top_k, drive_model)

    @server.tool()
    def get_prediction(drive_id: str, date: str | None = None, snapshot_id: str | None = None) -> FailurePrediction:
        """Read the stored seven-day prediction for a drive: uncalibrated score, decision
        threshold, threshold crossing, emitted research alert and the IDs of the exact
        evidence. Never runs inference. date is ISO (YYYY-MM-DD); omit it for the
        configured demo date. snapshot_id pins the exact stored snapshot. A null decision
        flag means its state is unknown."""
        return _reported(tools.get_prediction, backend, drive_id, date, snapshot_id)

    @server.tool()
    def explain_prediction(
        drive_id: str, date: str | None = None, top_n: int = 5, snapshot_id: str | None = None
    ) -> PredictionExplanation:
        """Read the stored SHAP contributions of a drive's prediction: the top_n (1 to 15)
        by absolute size, with signs, in raw log-odds. The baseline plus all 79 contributions
        gives the raw margin; the returned subset does not. found is false when no
        explanation is stored. date and snapshot_id pin the exact prediction."""
        return _reported(tools.explain_prediction, backend, drive_id, date, top_n, snapshot_id)

    @server.tool()
    def get_smart_history(
        drive_id: str, attributes: list[int], days: int = 30, date: str | None = None, snapshot_id: str | None = None
    ) -> SmartHistory:
        """Read observed raw SMART values for one drive over the last days (1 to 90, within
        the visible window). attributes are SMART IDs, at most 10 per call; the result lists
        available_attribute_ids, the IDs stored for the drive. A null value is a
        missing measurement, absent dates have no telemetry, and zero is a real
        observation. date and snapshot_id pin the stored context."""
        return _reported(tools.get_smart_history, backend, drive_id, attributes, days, date, snapshot_id)

    @server.tool()
    def get_drive_evidence(drive_id: str, date: str | None = None, snapshot_id: str | None = None) -> DriveEvidence:
        """Read the stored hardware metadata (model, capacity) and observable notes for one
        drive, date and snapshot. The notes describe observations, not diagnoses."""
        return _reported(tools.get_drive_evidence, backend, drive_id, date, snapshot_id)

    @server.tool()
    def get_model_performance(drive_model: str | None = None) -> ModelPerformance:
        """Get the predictive model's prediction horizon, decision threshold, evaluation
        metrics and known limitations. drive_model selects the hardware model's threshold."""
        return _reported(tools.get_model_performance, backend, drive_model)

    @server.tool()
    def get_model_features() -> ModelFeatures:
        """List the predictive model's input features: all 79, in model order, each with its
        position, name and meaning. not_model_inputs names stored data the model does not use.
        Describes the model, not a drive. What a feature means is in the documentation."""
        return _reported(tools.get_model_features, backend)

    return server
