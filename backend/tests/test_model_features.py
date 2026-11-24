"""The get_model_features tool: the model's 79 ordered inputs, read from the checksummed schema."""
import json
import shutil

import pytest

from drivepulse.chat.agent import ToolCall
from drivepulse.chat.api.catalog import inspect_source
from drivepulse.chat.api.context import EvidenceContext
from drivepulse.chat.api.store import ChatError
from drivepulse.chat.api.tool_results import compact_json
from drivepulse.prediction.features import HANDOFF, SCHEMA, input_features
from test_chat_api import database  # noqa: F401 (database is a fixture)


def test_schema_lists_the_79_inputs_in_model_order():
    schema = input_features()
    names = [name for _, name, _ in schema["features"]]
    assert [position for position, _, _ in schema["features"]] == list(range(79))
    assert names[0] == "model" and names[13] == "smart_197_pending_sectors_raw"
    assert len(set(names)) == 79
    assert schema["not_model_inputs"] == ["SMART 191 (stored telemetry)", "drive capacity (stored metadata)"]


def test_a_modified_schema_is_refused(tmp_path):
    for name in ("manifest.json", SCHEMA):
        target = tmp_path / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(HANDOFF / name, target)
    assert input_features(tmp_path)["features"]
    edited = (tmp_path / SCHEMA).read_text(encoding="utf-8").replace("smart_197_pending_sectors_raw", "smart_197_other_raw")
    (tmp_path / SCHEMA).write_text(edited, encoding="utf-8")
    with pytest.raises(ValueError, match="checksum mismatch"):
        input_features(tmp_path)


def test_stored_backend_returns_every_feature_within_the_result_limit(database):
    result = database[1].model_features()
    assert result.found and result.feature_count == 79 == len(result.features)
    assert result.model_version and result.pipeline_version == "Gold-v1-strict-slope-NULL-v1"
    compact = compact_json(json.dumps(result.model_dump()), "get_model_features")
    assert len(compact.encode()) < 12288 and "days_since_last_increase_30d__smart_197_pending_sectors_raw" in compact


def test_source_card_opens_the_same_feature_list_and_rejects_a_changed_version(database):
    backend = database[1]
    result = json.dumps(backend.model_features().model_dump())
    [citation] = EvidenceContext(backend).citations(ToolCall("get_model_features", {}, result))
    assert citation["kind"] == "model_metadata" and citation["tool"] == "get_model_features"
    inspected = inspect_source(EvidenceContext(backend), citation)
    assert inspected["title"] == "Model input features" and json.loads(inspected["body"])["feature_count"] == 79
    for changed in ({"model_version": "different"}, {"pipeline_version": "different"}, {"source_id": "different"}):
        with pytest.raises(ChatError):
            inspect_source(EvidenceContext(backend), dict(citation, **changed))


def test_no_source_card_when_the_list_was_not_found():
    not_found = json.dumps({"found": False, "reason": "No input feature list in sample mode"})
    assert EvidenceContext(type("B", (), {"source_id": "s"})()).citations(ToolCall("get_model_features", {}, not_found)) == []
