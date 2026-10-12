"""Investigation tools exposed through MCP.

Limits are enforced here, not only in the prompt. Invalid arguments raise
`ValueError`, which MCP reports to the caller as a tool error.
"""

from datetime import date as _date

from drivepulse.mcp.backends import ToolBackend
from drivepulse.mcp.schemas import (
    FailurePrediction,
    KnowledgeSearchResult,
    ModelPerformance,
    PredictionExplanation,
    SmartHistory,
)

MAX_TOP_K = 10
MAX_EXPLANATION_FEATURES = 15
MAX_SMART_ATTRIBUTES = 10
MAX_HISTORY_DAYS = 90


def _require_range(name: str, value: int, maximum: int) -> None:
    if not 1 <= value <= maximum:
        raise ValueError(f"{name} must be between 1 and {maximum}, got {value}")


def _require_iso_date(value: str | None) -> str | None:
    if value is None:
        return None
    try:
        if len(value) != 10:
            raise ValueError
        _date.fromisoformat(value)
    except ValueError:
        raise ValueError(f"date must be an ISO date (YYYY-MM-DD), got {value!r}") from None
    return value


def _require_drive_id(drive_id: str) -> str:
    drive_id = drive_id.strip()
    if not drive_id:
        raise ValueError("drive_id must not be empty")
    return drive_id


def search_knowledge_base(
    backend: ToolBackend, query: str, top_k: int = 5
) -> KnowledgeSearchResult:
    if not query.strip():
        raise ValueError("query must not be empty")
    _require_range("top_k", top_k, MAX_TOP_K)
    return backend.search_knowledge(query.strip(), top_k)


def get_failure_prediction(
    backend: ToolBackend, drive_id: str, date: str | None = None
) -> FailurePrediction:
    return backend.failure_prediction(_require_drive_id(drive_id), _require_iso_date(date))


def explain_prediction(
    backend: ToolBackend, drive_id: str, date: str | None = None, top_n: int = 5
) -> PredictionExplanation:
    _require_range("top_n", top_n, MAX_EXPLANATION_FEATURES)
    return backend.explain_prediction(_require_drive_id(drive_id), _require_iso_date(date), top_n)


def get_smart_history(
    backend: ToolBackend, drive_id: str, attributes: list[int], days: int = 30
) -> SmartHistory:
    if not 1 <= len(attributes) <= MAX_SMART_ATTRIBUTES:
        raise ValueError(f"attributes must contain 1 to {MAX_SMART_ATTRIBUTES} SMART IDs")
    _require_range("days", days, MAX_HISTORY_DAYS)
    return backend.smart_history(_require_drive_id(drive_id), attributes, days)


def get_model_performance(
    backend: ToolBackend, drive_model: str | None = None
) -> ModelPerformance:
    return backend.model_performance(drive_model)
