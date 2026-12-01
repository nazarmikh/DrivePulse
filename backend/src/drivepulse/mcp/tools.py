"""Investigation tools exposed through MCP.

Limits are enforced here, not only in the prompt. Invalid arguments raise
`ValueError`, which MCP reports to the caller as a tool error.
"""

from datetime import date as _date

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


def search_knowledge(
    backend: ToolBackend, query: str, top_k: int = 5, drive_model: str | None = None
) -> KnowledgeSearchResult:
    if not query.strip() or len(query) > 512:
        raise ValueError("query must not be empty and must be at most 512 characters")
    _require_range("top_k", top_k, MAX_TOP_K)
    if drive_model is None:
        return backend.search_knowledge(query.strip(), top_k)
    return backend.search_knowledge(query.strip(), top_k, drive_model)


def get_prediction(
    backend: ToolBackend, drive_id: str, date: str | None = None, snapshot_id: str | None = None
) -> FailurePrediction:
    return backend.failure_prediction(_require_drive_id(drive_id), _require_iso_date(date), _snapshot_id(snapshot_id))


def _snapshot_id(value):
    if value is not None and (not isinstance(value, str) or not value.strip() or value != value.strip()):
        raise ValueError("snapshot_id must be a nonempty exact stored identifier")
    return value


def explain_prediction(
    backend: ToolBackend, drive_id: str, date: str | None = None, top_n: int = 5, snapshot_id: str | None = None
) -> PredictionExplanation:
    _require_range("top_n", top_n, MAX_EXPLANATION_FEATURES)
    return backend.explain_prediction(_require_drive_id(drive_id), _require_iso_date(date), top_n, _snapshot_id(snapshot_id))


def get_smart_history(
    backend: ToolBackend, drive_id: str, attributes: list[int], days: int = 30, date: str | None = None, snapshot_id: str | None = None
) -> SmartHistory:
    if not 1 <= len(attributes) <= MAX_SMART_ATTRIBUTES:
        raise ValueError(f"attributes must contain 1 to {MAX_SMART_ATTRIBUTES} SMART IDs")
    _require_range("days", days, MAX_HISTORY_DAYS)
    return backend.smart_history(_require_drive_id(drive_id), attributes, days, _require_iso_date(date), _snapshot_id(snapshot_id))


def get_drive_evidence(backend: ToolBackend, drive_id: str, date: str | None = None, snapshot_id: str | None = None) -> DriveEvidence:
    return backend.drive_evidence(_require_drive_id(drive_id), _require_iso_date(date), _snapshot_id(snapshot_id))


def get_model_performance(
    backend: ToolBackend, drive_model: str | None = None
) -> ModelPerformance:
    return backend.model_performance(drive_model)


def get_model_features(backend: ToolBackend) -> ModelFeatures:
    return backend.model_features()


def find_drives(backend: ToolBackend, **criteria):
    from .fleet import parameters
    return backend.find_drives(**parameters(**criteria))
