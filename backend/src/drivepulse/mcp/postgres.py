"""Source-scoped stored investigation evidence; no inference or SHAP on reads."""
from drivepulse.mcp.schemas import (
    FailurePrediction, KnowledgeSearchResult, ModelPerformance,
    PredictionExplanation, SmartHistory, SmartPoint, SmartSeries,
)
from drivepulse.storage.database import connect
from drivepulse.storage.repository import PredictionRepository


class PostgresBackend:
    def __init__(self, url, *, source_id, demo_date, stream_id):
        from datetime import date
        if date.fromisoformat(demo_date).isoformat() != demo_date:
            raise ValueError("An explicit ISO historical context date is required")
        self.repository = PredictionRepository(url)
        self.source_id = source_id
        self.demo_date = demo_date
        self.stream_id = stream_id
        with connect(url) as conn:
            stream = conn.execute("SELECT 1 FROM alert_streams WHERE source_id=%s AND stream_id=%s", (source_id, stream_id)).fetchone()
            if stream is None:
                raise ValueError("Configured alert stream does not belong to the source")

    def _stored(self, drive_id, date=None):
        selected = date or self.demo_date
        if selected > self.demo_date:
            raise ValueError("Requested date is after the configured historical context date")
        return self.repository.prediction(drive_id, selected, source_id=self.source_id, stream_id=self.stream_id)

    def search_knowledge(self, query, top_k):
        return KnowledgeSearchResult(query=query, results=[], no_relevant_results=True)

    def failure_prediction(self, drive_id, date):
        stored = self._stored(drive_id, date)
        if stored is None:
            return FailurePrediction(found=False, drive_id=drive_id, reason="No stored prediction for this source and date")
        p, d = stored["prediction"], stored["alert_decision"]
        return FailurePrediction(found=True, drive_id=drive_id, date=p["prediction_date"],
            prediction_id=p["prediction_id"], snapshot_id=p["snapshot_id"], snapshot_sha256=stored["snapshot"]["snapshot_sha256"],
            model_version=p["model_version"], model_sha256=p["model_sha256"], pipeline_version=p["pipeline_version"],
            contract_sha256=p["contract_sha256"], uncalibrated_score=p["uncalibrated_score"], window_days=p["horizon_days"],
            threshold=None if d is None else d["threshold"], threshold_crossing=None if d is None else d["threshold_crossing"],
            emitted_research_alert=None if d is None else d["emitted_research_alert"],
            suppressed_by_cooldown=None if d is None else d["suppressed_by_cooldown"],
            decision_id=None if d is None else d["decision_id"], stream_id=self.stream_id,
            research_policy_id=None if d is None else d["research_policy_id"], policy_sha256=None if d is None else d["policy_sha256"],
            source_id=self.source_id, source_kind=stored["source_kind"], provenance=stored["provenance"])

    def explain_prediction(self, drive_id, date, top_n):
        stored = self._stored(drive_id, date)
        return PredictionExplanation(found=False, drive_id=drive_id,
            reason="No stored explanation for this exact prediction/snapshot; SHAP calculation is outside this milestone",
            date=date or self.demo_date, prediction_id=None if stored is None else stored["prediction"]["prediction_id"],
            snapshot_id=None if stored is None else stored["prediction"]["snapshot_id"])

    def smart_history(self, drive_id, attributes, days):
        rows = self.repository.telemetry(drive_id, source_id=self.source_id, through_date=self.demo_date, days=days)
        series = []
        for attribute in attributes:
            key = f"smart_{attribute}_raw"
            points = [SmartPoint(date=r["record"]["date"], raw=r["record"][key]) for r in rows if key in r["record"]]
            if points:
                series.append(SmartSeries(attribute_id=attribute, name=f"SMART {attribute} raw (vendor encoding)", points=points))
        if not series:
            return SmartHistory(found=False, drive_id=drive_id, reason="No stored telemetry for requested source, window and attributes")
        origins = sorted({r["record"].get("history_origin", "source telemetry; completeness not established") for r in rows})
        return SmartHistory(found=True, drive_id=drive_id, source=f"{self.source_id} ({rows[0]['source_kind']}); {'; '.join(origins)}",
                            series=series, source_id=self.source_id, source_kind=rows[0]["source_kind"], provenance=rows[0]["provenance"])

    def model_performance(self, drive_model):
        with connect(self.repository.url) as conn:
            stream = conn.execute("SELECT configuration FROM alert_streams WHERE stream_id=%s", (self.stream_id,)).fetchone()["configuration"]
            model = conn.execute("SELECT metadata FROM artifact_versions WHERE version_id=%s", ("model:" + stream["model_sha256"],)).fetchone()["metadata"]
            policy = conn.execute("SELECT metadata FROM artifact_versions WHERE version_id=%s", ("policy:" + stream["policy_sha256"],)).fetchone()["metadata"]
        if drive_model is not None and drive_model not in policy["thresholds"]:
            return ModelPerformance(found=False, drive_model=drive_model, reason="Unsupported hardware model")
        return ModelPerformance(found=True, model_version=model["model_version"], drive_model=drive_model,
            horizon_days=7, threshold=None if drive_model is None else policy["thresholds"][drive_model],
            research_policy_id=policy["policy_id"], limitations=[
                "Uncalibrated seven-day score; not a failure probability or physical diagnosis",
                "Verification fixtures are illustrative and not a statistical evaluation",
                "No additional model-driven maintenance intervention supported robustly",
                "Evaluation metrics are not loaded by this storage milestone"])
