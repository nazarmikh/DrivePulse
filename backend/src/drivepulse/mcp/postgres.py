"""Source-scoped stored investigation evidence; no inference or SHAP on reads."""
import re

from drivepulse.mcp.schemas import (
    FailurePrediction, KnowledgeSearchResult, ModelFeature, ModelFeatures, ModelPerformance,
    PredictionExplanation, SmartHistory, SmartPoint, SmartSeries, DriveEvidence, FeatureContribution,
)
from drivepulse.prediction.features import input_features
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
        self.dataset = self.repository.dataset(source_id)
        if self.dataset and demo_date != self.dataset["demo_date"].isoformat():
            raise ValueError("Configured date must match the dataset's fixed historical today")
        with connect(url) as conn:
            stream = conn.execute("SELECT 1 FROM alert_streams WHERE source_id=%s AND stream_id=%s", (source_id, stream_id)).fetchone()
            if stream is None:
                raise ValueError("Configured alert stream does not belong to the source")

    def _date(self, value=None):
        from datetime import date
        selected = value or self.demo_date
        if date.fromisoformat(selected).isoformat() != selected:
            raise ValueError("An ISO calendar date is required")
        if selected > self.demo_date:
            raise ValueError("Requested date is after the configured historical context date")
        return selected

    def _stored(self, drive_id, date=None, snapshot_id=None):
        return self.repository.prediction(drive_id, self._date(date), source_id=self.source_id, stream_id=self.stream_id, snapshot_id=snapshot_id)

    def search_knowledge(self, query, top_k, drive_model=None):
        return KnowledgeSearchResult(query=query, results=[], no_relevant_results=True, reason="knowledge_retrieval_not_configured; not proof no source exists")

    def failure_prediction(self, drive_id, date, snapshot_id=None):
        stored = self._stored(drive_id, date, snapshot_id)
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
            source_id=self.source_id, source_kind=stored["source_kind"], provenance=stored["provenance"],
            research_policy_version=None if d is None else d.get("research_policy_version"),
            status_origin=None if d is None else d.get("status_origin"),
            operational_provenance=None if d is None else d.get("operational_provenance"))

    def explain_prediction(self, drive_id, date, top_n, snapshot_id=None):
        if not 1 <= top_n <= 15:
            raise ValueError("top_n must be between 1 and 15")
        stored = self._stored(drive_id, date, snapshot_id)
        explanation = None if stored is None else self.repository.explanation(stored["prediction"], stored["snapshot"])
        if explanation is not None:
            import re
            ranked = sorted(explanation["features"], key=lambda t: (-abs(t["shap_value"]), t["feature_index"]))[:top_n]
            features = []
            for term in ranked:
                smart = re.search(r"(?:^|__)smart_(\d+)_", term["feature"])
                value = term["shap_value"]
                features.append(FeatureContribution(feature=term["feature"], feature_index=term["feature_index"],
                    feature_value=term["feature_value"], shap_value=value,
                    smart_attribute_id=None if smart is None else int(smart.group(1)),
                    direction="increases_model_output" if value > 0 else "decreases_model_output" if value < 0 else "no_effect"))
            return PredictionExplanation(found=True, drive_id=drive_id, date=explanation["prediction_date"],
                explanation_id=explanation["explanation_id"], prediction_id=explanation["prediction_id"],
                snapshot_id=explanation["snapshot_id"], snapshot_sha256=explanation["snapshot_sha256"],
                model_version=explanation["model_version"], model_sha256=explanation["model_sha256"],
                pipeline_version=explanation["pipeline_version"], contract_sha256=explanation["contract_sha256"],
                method=explanation["method"], output_scale=explanation["output_scale"], baseline=explanation["baseline"],
                raw_margin=explanation["raw_margin"], contribution_sum=explanation["contribution_sum"],
                uncalibrated_score=explanation["stored_uncalibrated_score"], feature_count=79, returned_feature_count=len(features),
                features=features, interpretation=explanation["interpretation"])
        return PredictionExplanation(found=False, drive_id=drive_id,
            reason="No matching stored explanation for this exact prediction/snapshot/model; run explicit explanation preparation",
            prediction_id=None if stored is None else stored["prediction"]["prediction_id"],
            snapshot_id=None if stored is None else stored["prediction"]["snapshot_id"],
            snapshot_sha256=None if stored is None else stored["snapshot"]["snapshot_sha256"])

    def smart_history(self, drive_id, attributes, days, date=None, snapshot_id=None):
        selected = self._date(date)
        stored = self._stored(drive_id, selected, snapshot_id)
        if snapshot_id is not None and stored is None:
            return SmartHistory(found=False, drive_id=drive_id, reason="No matching drive/date/source/snapshot context")
        rows = self.repository.telemetry(drive_id, source_id=self.source_id, through_date=selected, days=days)
        available = sorted({int(m.group(1)) for r in rows for k in r["record"] if (m := re.fullmatch(r"smart_(\d+)_raw", k))})
        series = []
        for attribute in attributes:
            key = f"smart_{attribute}_raw"
            points = [SmartPoint(date=r["record"]["date"], raw=r["record"][key]) for r in rows if key in r["record"]]
            if points:
                series.append(SmartSeries(attribute_id=attribute, name=f"SMART {attribute} raw (vendor encoding)", points=points))
        if not series:
            return SmartHistory(found=False, drive_id=drive_id, available_attribute_ids=available,
                                reason="No stored telemetry for requested source, window and attributes")
        origins = sorted({r["record"].get("history_origin", "source telemetry; completeness not established") for r in rows})
        return SmartHistory(found=True, drive_id=drive_id, source=f"{self.source_id} ({rows[0]['source_kind']}); {'; '.join(origins)}",
                            series=series, available_attribute_ids=available, source_id=self.source_id, source_kind=rows[0]["source_kind"], provenance=rows[0]["provenance"],
                            as_of_date=selected, snapshot_id=None if stored is None else stored["snapshot"]["snapshot_id"],
                            prediction_id=None if stored is None else stored["prediction"]["prediction_id"],
                            visible_start=None if self.dataset is None else self.dataset["visible_start"].isoformat(),
                            visible_end=None if self.dataset is None else self.dataset["visible_end"].isoformat())

    def drive_evidence(self, drive_id, date=None, snapshot_id=None):
        selected = self._date(date)
        evidence = self.repository.drive_evidence(drive_id, selected, source_id=self.source_id, stream_id=self.stream_id, snapshot_id=snapshot_id)
        if evidence is None:
            return DriveEvidence(found=False, drive_id=drive_id, reason="No matching stored drive/date/source/snapshot context")
        return DriveEvidence(found=True, drive_id=drive_id, date=selected, source_id=self.source_id, **evidence)

    def model_features(self):
        with connect(self.repository.url) as conn:
            stream = conn.execute("SELECT configuration FROM alert_streams WHERE stream_id=%s", (self.stream_id,)).fetchone()["configuration"]
            model = conn.execute("SELECT metadata FROM artifact_versions WHERE version_id=%s", ("model:" + stream["model_sha256"],)).fetchone()["metadata"]
        schema = input_features()
        if len(schema["features"]) != model["feature_count"]:
            raise ValueError("The feature schema does not match the stored model's feature count")
        return ModelFeatures(found=True, model_version=model["model_version"], pipeline_version=schema["pipeline_version"],
            feature_count=len(schema["features"]), not_model_inputs=schema["not_model_inputs"],
            features=[ModelFeature(position=p, name=n, meaning=m) for p, n, m in schema["features"]])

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
                "Fixtures/demonstrations are curated samples, not representative fleet evaluation",
                "No additional model-driven maintenance intervention supported robustly",
                "Evaluation metrics are not loaded by this storage milestone"])

    def find_drives(self, **criteria):
        from .fleet import discover
        return discover(self, criteria)
