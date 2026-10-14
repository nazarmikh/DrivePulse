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
    chunk_id: str | None = None
    url: str | None = None
    local_reference: str | None = None
    page: int | None = None
    publisher: str | None = None
    version: str | None = None
    hardware: list[str] = Field(default_factory=list)
    reuse_constraints: str | None = None
    score_semantics: str = "hybrid retrieval ranking signal, not factual confidence"


class KnowledgeSearchResult(BaseModel):
    query: str
    results: list[Passage] = Field(default_factory=list)
    no_relevant_results: bool
    reason: str | None = None
    corpus_version: str | None = None
    searched_hardware: list[str] = Field(default_factory=list)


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
    research_policy_version: str | None = None
    status_origin: str | None = None
    operational_provenance: dict | None = None


class FeatureContribution(BaseModel):
    feature: str
    smart_attribute_id: int | None = None
    shap_value: float
    direction: str  # Stored explanations use increases_model_output/decreases_model_output/no_effect.
    feature_value: str | int | float | None = None
    feature_index: int | None = None


class PredictionExplanation(BaseModel):
    found: bool
    drive_id: str
    reason: str | None = None
    date: str | None = None
    model_version: str | None = None
    features: list[FeatureContribution] = Field(default_factory=list)
    prediction_id: str | None = None
    snapshot_id: str | None = None
    snapshot_sha256: str | None = None
    explanation_id: str | None = None
    model_sha256: str | None = None
    pipeline_version: str | None = None
    contract_sha256: str | None = None
    method: str | None = None
    output_scale: str | None = None
    baseline: float | None = None
    raw_margin: float | None = None
    contribution_sum: float | None = None
    uncalibrated_score: float | None = None
    feature_count: int | None = None
    returned_feature_count: int | None = None
    interpretation: str | None = None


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
    as_of_date: str | None = None
    snapshot_id: str | None = None
    prediction_id: str | None = None
    warmup_excluded: bool = True
    visible_start: str | None = None
    visible_end: str | None = None


class DriveEvidence(BaseModel):
    found: bool
    drive_id: str
    date: str | None = None
    reason: str | None = None
    prediction_id: str | None = None
    snapshot_id: str | None = None
    snapshot_sha256: str | None = None
    drive_metadata: dict | None = None
    observable_notes: dict | None = None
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
