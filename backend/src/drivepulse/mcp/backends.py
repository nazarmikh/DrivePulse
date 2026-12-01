"""Data access behind the tools.

Real retrieval and prediction integrations implement `ToolBackend`. Until they
exist, `SampleBackend` serves clearly marked sample data so the tool contracts
can be exercised and tested.
"""

from typing import Protocol

from drivepulse.mcp.schemas import (
    FailurePrediction,
    FeatureContribution,
    KnowledgeSearchResult,
    ModelFeatures,
    ModelPerformance,
    PredictionExplanation,
    SmartHistory,
    SmartPoint,
    SmartSeries,
    DriveEvidence,
)


class ToolBackend(Protocol):
    def find_drives(self, **criteria): ...

    def search_knowledge(self, query: str, top_k: int, drive_model: str | None = None) -> KnowledgeSearchResult: ...

    def failure_prediction(self, drive_id: str, date: str | None, snapshot_id: str | None = None) -> FailurePrediction: ...

    def explain_prediction(
        self, drive_id: str, date: str | None, top_n: int, snapshot_id: str | None = None
    ) -> PredictionExplanation: ...

    def smart_history(
        self, drive_id: str, attributes: list[int], days: int, date: str | None = None, snapshot_id: str | None = None
    ) -> SmartHistory: ...

    def model_performance(self, drive_model: str | None) -> ModelPerformance: ...

    def model_features(self) -> ModelFeatures: ...

    def drive_evidence(self, drive_id: str, date: str | None = None, snapshot_id: str | None = None) -> DriveEvidence: ...


SAMPLE_MODEL_VERSION = "sample-0"
SAMPLE_THRESHOLD = 0.5
SAMPLE_HORIZON_DAYS = 7
SAMPLE_SOURCE = "sample-data (not real Backblaze telemetry)"

_SMART_NAMES = {5: "Reallocated Sectors Count", 187: "Reported Uncorrectable Errors"}

_SAMPLE_DRIVES: dict[str, dict] = {
    "SAMPLE-HEALTHY-1": {
        "date": "2025-01-31",
        "score": 0.02,
        "features": [("smart_5_raw_delta_7d", 5, -0.01, "decreases_model_output")],
        "history": {5: [0.0, 0.0, 0.0], 187: [0.0, 0.0, 0.0]},
    },
    "SAMPLE-FAILING-1": {
        "date": "2025-01-31",
        "score": 0.91,
        "features": [
            ("smart_5_raw_delta_7d", 5, 0.42, "increases_model_output"),
            ("smart_187_raw", 187, 0.31, "increases_model_output"),
            ("smart_9_raw", 9, 0.02, "increases_model_output"),
        ],
        "history": {5: [0.0, 8.0, 96.0], 187: [0.0, 1.0, 12.0]},
    },
}


class SampleBackend:
    """Serves fixed sample data; the knowledge base is empty."""

    def find_drives(self, **criteria):
        from .fleet import FleetQuery
        from .schemas import FleetSearch
        FleetQuery(**criteria)
        return FleetSearch(available=False, reason='Fleet discovery is unavailable in sample mode')

    def search_knowledge(self, query: str, top_k: int, drive_model: str | None = None) -> KnowledgeSearchResult:
        return KnowledgeSearchResult(query=query, results=[], no_relevant_results=True, reason="knowledge_retrieval_not_configured; not proof no source exists")

    def failure_prediction(self, drive_id: str, date: str | None, snapshot_id: str | None = None) -> FailurePrediction:
        if snapshot_id is not None:
            return FailurePrediction(found=False, drive_id=drive_id, reason="Sample mode has no stored snapshot references")
        drive = _SAMPLE_DRIVES.get(drive_id)
        if drive is None:
            return FailurePrediction(found=False, drive_id=drive_id, reason="unknown drive")
        if date is not None and date != drive["date"]:
            return FailurePrediction(
                found=False, drive_id=drive_id, reason=f"no sample prediction for {date}"
            )
        return FailurePrediction(
            found=True,
            drive_id=drive_id,
            date=drive["date"],
            uncalibrated_score=drive["score"],
            threshold=SAMPLE_THRESHOLD,
            threshold_crossing=drive["score"] >= SAMPLE_THRESHOLD,
            window_days=SAMPLE_HORIZON_DAYS,
            model_version=SAMPLE_MODEL_VERSION,
        )

    def explain_prediction(
        self, drive_id: str, date: str | None, top_n: int, snapshot_id: str | None = None
    ) -> PredictionExplanation:
        if snapshot_id is not None:
            return PredictionExplanation(found=False, drive_id=drive_id, reason="Sample mode has no stored snapshot references")
        drive = _SAMPLE_DRIVES.get(drive_id)
        if drive is None:
            return PredictionExplanation(found=False, drive_id=drive_id, reason="unknown drive")
        if date is not None and date != drive["date"]:
            return PredictionExplanation(
                found=False, drive_id=drive_id, reason=f"no sample prediction for {date}"
            )
        features = [
            FeatureContribution(
                feature=name,
                smart_attribute_id=attribute_id,
                shap_value=value,
                direction=direction,
            )
            for name, attribute_id, value, direction in drive["features"][:top_n]
        ]
        return PredictionExplanation(
            found=True,
            drive_id=drive_id,
            date=drive["date"],
            model_version=SAMPLE_MODEL_VERSION,
            features=features,
        )

    def smart_history(self, drive_id: str, attributes: list[int], days: int, date: str | None = None, snapshot_id: str | None = None) -> SmartHistory:
        if snapshot_id is not None:
            return SmartHistory(found=False, drive_id=drive_id, reason="Sample mode has no stored snapshot references")
        drive = _SAMPLE_DRIVES.get(drive_id)
        if drive is None:
            return SmartHistory(found=False, drive_id=drive_id, reason="unknown drive")
        if date is not None and date != drive["date"]:
            return SmartHistory(found=False, drive_id=drive_id, reason="No sample telemetry context for requested date")
        series = []
        for attribute_id in attributes:
            values = drive["history"].get(attribute_id)
            if values is None:
                continue
            points = [
                SmartPoint(date=f"2025-01-{29 + index:02d}", raw=value)
                for index, value in enumerate(values)
            ][-days:]
            series.append(
                SmartSeries(
                    attribute_id=attribute_id,
                    name=_SMART_NAMES.get(attribute_id, f"SMART {attribute_id}"),
                    points=points,
                )
            )
        if not series:
            return SmartHistory(
                found=False, drive_id=drive_id, reason="no data for requested attributes",
                available_attribute_ids=sorted(drive["history"]),
            )
        return SmartHistory(found=True, drive_id=drive_id, source=SAMPLE_SOURCE, series=series,
                            available_attribute_ids=sorted(drive["history"]))

    def drive_evidence(self, drive_id: str, date: str | None = None, snapshot_id: str | None = None) -> DriveEvidence:
        return DriveEvidence(found=False, drive_id=drive_id, reason="No stored metadata/notes in sample mode")

    def model_features(self) -> ModelFeatures:
        return ModelFeatures(found=False, reason="No input feature list in sample mode: the predictive model is not integrated.")

    def model_performance(self, drive_model: str | None) -> ModelPerformance:
        if drive_model is not None:
            return ModelPerformance(
                found=False,
                reason="no per-drive-model results available",
                drive_model=drive_model,
            )
        return ModelPerformance(
            found=True,
            model_version=SAMPLE_MODEL_VERSION,
            horizon_days=SAMPLE_HORIZON_DAYS,
            threshold=SAMPLE_THRESHOLD,
            metrics=None,
            evaluated_on=None,
            limitations=["No evaluation results: the predictive model is not integrated."],
        )
