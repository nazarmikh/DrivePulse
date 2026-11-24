import pytest

from drivepulse.mcp import tools
from drivepulse.mcp.backends import SampleBackend
from drivepulse.mcp.schemas import SmartHistory, SmartPoint, SmartSeries

backend = SampleBackend()


def test_knowledge_search_reports_no_results_explicitly():
    result = tools.search_knowledge(backend, "what is smart 5")
    assert result.no_relevant_results is True
    assert result.results == []


@pytest.mark.parametrize("top_k", [0, 11])
def test_knowledge_search_rejects_out_of_range_top_k(top_k):
    with pytest.raises(ValueError, match="top_k"):
        tools.search_knowledge(backend, "query", top_k)


def test_knowledge_search_rejects_blank_query():
    with pytest.raises(ValueError, match="query"):
        tools.search_knowledge(backend, "   ")


def test_prediction_for_known_drive_carries_provenance():
    result = tools.get_prediction(backend, "SAMPLE-FAILING-1")
    assert result.found
    assert result.uncalibrated_score == 0.91
    assert result.window_days == 7
    assert result.model_version


def test_prediction_reports_threshold_and_flag():
    failing = tools.get_prediction(backend, "SAMPLE-FAILING-1")
    healthy = tools.get_prediction(backend, "SAMPLE-HEALTHY-1")
    assert failing.threshold == healthy.threshold == 0.5
    assert failing.threshold_crossing is True
    assert healthy.threshold_crossing is False


def test_prediction_for_unknown_drive_is_explicit_not_a_guess():
    result = tools.get_prediction(backend, "NOPE")
    assert not result.found
    assert result.uncalibrated_score is None
    assert result.reason


def test_blank_drive_id_is_rejected():
    with pytest.raises(ValueError, match="drive_id"):
        tools.get_prediction(backend, " ")


def test_explanation_respects_top_n():
    result = tools.explain_prediction(backend, "SAMPLE-FAILING-1", top_n=2)
    assert len(result.features) == 2
    assert result.features[0].smart_attribute_id == 5


@pytest.mark.parametrize("top_n", [0, 16])
def test_explanation_rejects_out_of_range_top_n(top_n):
    with pytest.raises(ValueError, match="top_n"):
        tools.explain_prediction(backend, "SAMPLE-FAILING-1", top_n=top_n)


def test_smart_history_returns_requested_series_only():
    result = tools.get_smart_history(backend, "SAMPLE-FAILING-1", [5], days=2)
    assert result.found
    assert [series.attribute_id for series in result.series] == [5]
    assert len(result.series[0].points) == 2
    assert "sample" in result.source


def test_smart_history_without_data_for_attributes_is_explicit():
    result = tools.get_smart_history(backend, "SAMPLE-FAILING-1", [999])
    assert not result.found
    assert result.series == []


def test_smart_history_rejects_too_many_attributes():
    with pytest.raises(ValueError, match="attributes"):
        tools.get_smart_history(backend, "SAMPLE-FAILING-1", list(range(11)))


def test_smart_history_rejects_empty_attributes():
    with pytest.raises(ValueError, match="attributes"):
        tools.get_smart_history(backend, "SAMPLE-FAILING-1", [])


@pytest.mark.parametrize("days", [0, 91])
def test_smart_history_rejects_out_of_range_days(days):
    with pytest.raises(ValueError, match="days"):
        tools.get_smart_history(backend, "SAMPLE-FAILING-1", [5], days=days)


@pytest.mark.parametrize("bad_date", ["31/01/2025", "2025-1-31", "20250131", "2025-02-30", ""])
def test_invalid_dates_are_rejected(bad_date):
    with pytest.raises(ValueError, match="YYYY-MM-DD"):
        tools.get_prediction(backend, "SAMPLE-FAILING-1", bad_date)
    with pytest.raises(ValueError, match="YYYY-MM-DD"):
        tools.explain_prediction(backend, "SAMPLE-FAILING-1", bad_date)


def test_date_without_a_prediction_is_not_found_instead_of_echoed():
    prediction = tools.get_prediction(backend, "SAMPLE-FAILING-1", "2024-06-01")
    explanation = tools.explain_prediction(backend, "SAMPLE-FAILING-1", "2024-06-01")
    assert not prediction.found and prediction.uncalibrated_score is None
    assert not explanation.found and explanation.features == []


def test_matching_date_returns_the_prediction():
    result = tools.get_prediction(backend, "SAMPLE-FAILING-1", "2025-01-31")
    assert result.found
    assert result.date == "2025-01-31"


def test_model_performance_has_no_fabricated_metrics():
    result = tools.get_model_performance(backend)
    assert result.found
    assert result.metrics is None
    assert result.horizon_days == 7
    assert result.threshold == 0.5
    assert result.limitations


def test_model_features_are_not_invented_in_sample_mode():
    result = tools.get_model_features(backend)
    assert not result.found and result.features == [] and "sample mode" in result.reason


def test_results_leave_out_fields_without_a_value_but_keep_meaningful_nulls():
    unknown = tools.get_prediction(backend, "NOPE").model_dump()
    assert unknown == {"found": False, "drive_id": "NOPE", "reason": "unknown drive", "score_semantics": unknown["score_semantics"]}
    known = tools.get_prediction(backend, "SAMPLE-FAILING-1").model_dump()
    assert "snapshot_id" not in known and "provenance" not in known
    assert known["emitted_research_alert"] is None and "emitted_research_alert" in known  # unknown, not absent
    missing = SmartHistory(found=True, drive_id="D", series=[SmartSeries(attribute_id=5, name="x", points=[SmartPoint(date="2026-01-01", raw=None)])])
    assert missing.model_dump()["series"][0]["points"][0] == {"date": "2026-01-01", "raw": None}  # a missing measurement stays visible


def test_sample_and_stored_vocabulary_match():
    explanation = tools.explain_prediction(backend, "SAMPLE-FAILING-1")
    assert {f.direction for f in explanation.features} <= {"increases_model_output", "decreases_model_output", "no_effect"}
    assert tools.get_drive_evidence(backend, "SAMPLE-FAILING-1", "2026-01-01").date is None  # not found: no date echoed


def test_smart_history_lists_the_attributes_stored_for_the_drive():
    found = tools.get_smart_history(backend, "SAMPLE-FAILING-1", [5])
    assert found.available_attribute_ids == [5, 187]
    unavailable = tools.get_smart_history(backend, "SAMPLE-FAILING-1", [999])
    assert not unavailable.found and unavailable.available_attribute_ids == [5, 187]  # tells the model what it can ask for
