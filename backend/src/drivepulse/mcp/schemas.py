"""Typed results returned by the investigation tools.

Every result carries provenance so answers can separate model estimates,
observed measurements and retrieved documents.
"""

from pydantic import BaseModel, Field


class Passage(BaseModel):
    source_id: str
    title: str
    section: str | None = None
    passage: str
    score: float


class KnowledgeSearchResult(BaseModel):
    query: str
    results: list[Passage] = Field(default_factory=list)
    no_relevant_results: bool


class FailurePrediction(BaseModel):
    found: bool
    drive_id: str
    reason: str | None = None
    date: str | None = None
    risk_score: float | None = None
    threshold: float | None = None
    flagged: bool | None = None
    window_days: int | None = None
    model_version: str | None = None
    # Legacy risk_score/flagged remain for SampleBackend compatibility only.
    prediction_id: str | None = None
    snapshot_id: str | None = None
    snapshot_sha256: str | None = None
    model_sha256: str | None = None
    contract_sha256: str | None = None
    pipeline_version: str | None = None
    uncalibrated_score: float | None = None
    score_semantics: str = "uncalibrated seven-day score; not a failure probability"
    decision_id: str | None = None
    stream_id: str | None = None
    research_policy_id: str | None = None
    policy_sha256: str | None = None
    threshold_crossing: bool | None = None
    emitted_research_alert: bool | None = None
    suppressed_by_cooldown: bool | None = None
    maintenance_recommendation: str | None = None
    source_id: str | None = None
    source_kind: str | None = None
    provenance: dict | None = None


class FeatureContribution(BaseModel):
    feature: str
    smart_attribute_id: int | None = None
    shap_value: float
    direction: str  # "increases_risk" or "decreases_risk"


class PredictionExplanation(BaseModel):
    found: bool
    drive_id: str
    reason: str | None = None
    date: str | None = None
    model_version: str | None = None
    features: list[FeatureContribution] = Field(default_factory=list)
    prediction_id: str | None = None
    snapshot_id: str | None = None


class SmartPoint(BaseModel):
    date: str
    raw: int | float | None = None
    normalized: float | None = None


class SmartSeries(BaseModel):
    attribute_id: int
    name: str
    points: list[SmartPoint]


class SmartHistory(BaseModel):
    found: bool
    drive_id: str
    reason: str | None = None
    source: str | None = None
    series: list[SmartSeries] = Field(default_factory=list)
    source_id: str | None = None
    source_kind: str | None = None
    provenance: dict | None = None


class ModelMetrics(BaseModel):
    precision: float
    recall: float
    pr_auc: float


class ModelPerformance(BaseModel):
    found: bool
    reason: str | None = None
    model_version: str | None = None
    drive_model: str | None = None
    horizon_days: int | None = None
    threshold: float | None = None
    metrics: ModelMetrics | None = None
    evaluated_on: str | None = None
    limitations: list[str] = Field(default_factory=list)
    research_policy_id: str | None = None
