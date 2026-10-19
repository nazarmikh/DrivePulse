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
        """Retrieve bounded reviewed documentation passages, not structured drive data.
        Optional drive_model pins exact hardware applicability (TOSHIBA MG07ACA14TA
        or TOSHIBA MG08ACA16TA). Normally request top_k=3; use separate calls
        per distinct selected model when comparing.
        Return source/chunk IDs, URL or local reference, page/section and applicability.
        Scores rank retrieval; they are not factual confidence. no_relevant_results
        indicates this configured corpus/search did not support the query, not proof
        that no source exists. Max top_k 10; query 1..512 characters. No paid API,
        prediction inference or SHAP computation is performed."""
        return _reported(tools.search_knowledge, backend, query, top_k, drive_model)

    @server.tool()
    def get_prediction(drive_id: str, date: str | None = None, snapshot_id: str | None = None) -> FailurePrediction:
        """Read a stored seven-day prediction; never trigger inference. The score is
        uncalibrated, not a failure probability or physical diagnosis. A threshold
        crossing differs from an emitted research alert after cooldown; null emitted
        flags mean state is unknown. Research flags are not maintenance recommendations.
        drive_id is the stable stored asset ID; date is ISO (YYYY-MM-DD). In PostgreSQL
        mode omit date for the configured historical context date. Sample mode serves
        labelled samples using legacy risk_score/flagged fields. Pass snapshot_id to
        pin exact evidence. Compare selected drives through separate bounded calls;
        retain each drive/date/snapshot context. Curated demos do not establish fleet
        precision; all flags means flags in the saved eligible scoring population."""
        return _reported(tools.get_prediction, backend, drive_id, date, snapshot_id)

    @server.tool()
    def explain_prediction(
        drive_id: str, date: str | None = None, top_n: int = 5, snapshot_id: str | None = None
    ) -> PredictionExplanation:
        """Read stored native LightGBM SHAP contributions for the exact prediction.
        Return top_n by absolute contribution, preserving signs. Baseline and shap_value
        are raw log-odds, not probability percentage points or SMART units. Baseline
        plus ALL 79 contributions reconstructs the raw margin; the returned subset
        alone does not. Attribution describes model output, not physical failure causes
        or maintenance actions. Max top_n is 15. Pin snapshot_id for exact context;
        unavailable explanations never trigger calculation on a read."""
        return _reported(tools.explain_prediction, backend, drive_id, date, top_n, snapshot_id)

    @server.tool()
    def get_smart_history(
        drive_id: str, attributes: list[int], days: int = 30, date: str | None = None, snapshot_id: str | None = None
    ) -> SmartHistory:
        """Get observed SMART telemetry for one drive over recent days. attributes are
        SMART attribute IDs (for example 5, 191, 197); at most 10. Max days is 90,
        limited to the dataset's advertised visible window. Feature warm-up rows are
        excluded. NULL means missing measurement; absent dates stay absent; zero is
        a real observation. Pin date/snapshot_id to the selected historical context.
        The fixed May-15 demo exports exactly these 16 raw SMART IDs:
        3, 4, 5, 9, 12, 192, 193, 194, 196, 197, 198, 199, 220, 222, 226, 191.
        For ALL measurements over its visible 30 days, request two batches PER drive:
        [3,4,5,9,12,192,193,194,196,197] then [198,199,220,222,226,191], days=30.
        Both batches are needed for completeness; report any rejected/missing evidence.
        For focused prediction explanations, request only relevant SHAP-directed IDs;
        do not fetch everything for every question or upon selection. Other datasets
        may expose different attributes; do not infer unavailable IDs or units."""
        return _reported(tools.get_smart_history, backend, drive_id, attributes, days, date, snapshot_id)

    @server.tool()
    def get_drive_evidence(drive_id: str, date: str | None = None, snapshot_id: str | None = None) -> DriveEvidence:
        """Read stored source metadata and observable notes for one exact drive/date/
        snapshot. Notes describe observations, not physical failure diagnoses or
        future outcomes. Use separate calls for each selected drive. No inference,
        explanations, RAG or outcome lookup is performed."""
        return _reported(tools.get_drive_evidence, backend, drive_id, date, snapshot_id)

    @server.tool()
    def get_model_performance(drive_model: str | None = None) -> ModelPerformance:
        """Get the predictive model's prediction horizon, decision threshold, evaluation
        metrics and known limitations. Use to judge how far a prediction can be
        trusted."""
        return _reported(tools.get_model_performance, backend, drive_model)

    return server
