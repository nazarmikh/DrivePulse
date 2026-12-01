"""Typed results returned by the investigation tools.

Every result carries provenance so answers can separate model estimates,
observed measurements and retrieved documents.
"""

from pydantic import BaseModel, Field, model_serializer

# Fields whose null is information, not absence: a missing SMART measurement, and decision flags
# that are unknown rather than false. Every other empty field is left out of the result.
NULL_MEANS_UNKNOWN = {"raw", "threshold_crossing", "emitted_research_alert", "suppressed_by_cooldown"}


class Result(BaseModel):
    """Base for tool results: fields without a value are omitted so the model reads only what exists."""

    @model_serializer(mode="wrap")
    def _omit_empty(self, handler):
        data = handler(self)
        keep = NULL_MEANS_UNKNOWN if data.get("found", True) else ()  # a not-found result has nothing to be unknown about
        return {key: value for key, value in data.items() if value is not None or key in keep}


class Passage(Result):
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


class KnowledgeSearchResult(Result):
    query: str
    results: list[Passage] = Field(default_factory=list)
    no_relevant_results: bool
    reason: str | None = None
    corpus_version: str | None = None
    searched_hardware: list[str] = Field(default_factory=list)


class FailurePrediction(Result):
    found: bool
    drive_id: str
    reason: str | None = None
    date: str | None = None
    threshold: float | None = None
    window_days: int | None = None
    model_version: str | None = None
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
    source_id: str | None = None
    source_kind: str | None = None
    provenance: dict | None = None
    research_policy_version: str | None = None
    status_origin: str | None = None
    operational_provenance: dict | None = None


class FeatureContribution(Result):
    feature: str
    smart_attribute_id: int | None = None
    shap_value: float
    direction: str  # Stored explanations use increases_model_output/decreases_model_output/no_effect.
    feature_value: str | int | float | None = None
    feature_index: int | None = None


class PredictionExplanation(Result):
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


class SmartPoint(Result):
    date: str
    raw: int | float | None = None
    normalized: float | None = None


class SmartSeries(Result):
    attribute_id: int
    name: str
    points: list[SmartPoint]


class SmartHistory(Result):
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
    available_attribute_ids: list[int] = Field(default_factory=list)  # SMART IDs this drive has stored raw values for
    warmup_excluded: bool = True
    visible_start: str | None = None
    visible_end: str | None = None


class DriveEvidence(Result):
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


class ModelMetrics(Result):
    precision: float
    recall: float
    pr_auc: float


class ModelPerformance(Result):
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


class ModelFeature(Result):
    position: int
    name: str
    meaning: str


class ModelFeatures(Result):
    found: bool
    reason: str | None = None
    model_version: str | None = None
    pipeline_version: str | None = None
    feature_count: int | None = None
    features: list[ModelFeature] = Field(default_factory=list)
    not_model_inputs: list[str] = Field(default_factory=list)


class FleetChange(Result):
    attribute_id: int
    before: int | float
    after: int | float
    delta: int | float
    missing_values: int


class FleetDrive(Result):
    dataset_id: str
    drive_id: str
    date: str
    prediction_id: str
    snapshot_id: str
    serial: str
    uncalibrated_score: float
    threshold: float | None = None
    threshold_crossing: bool | None = None
    observed_days: int
    missing_days: int
    history_complete: bool
    changes: list[FleetChange] = Field(default_factory=list)


class FleetGroup(Result):
    drive_model: str
    population_count: int
    matching_count: int
    flagged_count: int
    unflagged_count: int
    unknown_flag_count: int
    incomplete_history_count: int
    unavailable_change_count: int
    items: list[FleetDrive] = Field(default_factory=list)


class FleetSearch(Result):
    available: bool
    reason: str | None = None
    source_id: str | None = None
    date: str | None = None
    stream_id: str | None = None
    window_start: str | None = None
    window_end: str | None = None
    expected_days: int | None = None
    criteria: dict = Field(default_factory=dict)
    population_count: int = 0
    matching_count: int = 0
    groups: list[FleetGroup] = Field(default_factory=list)
    next_cursor: str | None = None
    population_sha256: str | None = None
    semantics: str = ('Curated demo population, not representative fleet rates. Scores are uncalibrated, not confidence or failure probabilities; rank separately by hardware family. Changes are end minus start raw values at exact window boundaries, not monotonic trends or physical diagnoses. Equal endpoints do not establish stability between them; inspect history for that. Complete history means all calendar rows and, when requested, non-null values for the specified attributes. Warm-up and future observations are excluded.')
