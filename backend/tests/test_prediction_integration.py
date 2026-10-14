from dataclasses import asdict, replace
import copy

import pytest

from drivepulse.prediction.model import ARTIFACT_ROOT, SnapshotScorer, load_json
from drivepulse.prediction.verification import verify


@pytest.fixture(scope="module")
def scorer():
    return SnapshotScorer()


def test_repository_inference_and_frozen_policy_match_handoff():
    result = verify()
    assert result["status"] == "PASS"
    assert result["independent_feature_anchors"] == 12


def test_score_identity_is_independent_of_alert_initialization(scorer):
    snapshots = scorer.snapshots(load_json(ARTIFACT_ROOT / "fixture/single_snapshot.json"))
    scores = scorer.score(snapshots)
    unknown_stream, _ = scorer.stream("fixture")
    initialized_stream, _ = scorer.stream("fixture", "2026-01-01")
    unknown = scorer.decisions(snapshots, scores, unknown_stream)
    known = scorer.decisions(snapshots, scores, initialized_stream, scorer.new_state("2026-01-01"))
    assert unknown[0].prediction_id == known[0].prediction_id == scores[0].prediction_id
    assert unknown[0].decision_id != known[0].decision_id
    assert unknown[0].emitted_research_alert is None
    assert not ({"threshold", "research_policy_id", "emitted_research_alert"} & asdict(scores[0]).keys())


def test_cooldown_calendar_boundary_and_invalid_batch_preserve_state(scorer):
    row = load_json(ARTIFACT_ROOT / "fixture/single_snapshot.json")[0]
    records = [{**copy.deepcopy(row), "prediction_date": d} for d in ["2026-01-31", "2026-02-01", "2026-02-07", "2026-02-08"]]
    snapshots = scorer.snapshots(records)
    scores = [replace(p, uncalibrated_score=1.0) for p in scorer.score(snapshots)]
    state = scorer.new_state("2026-01-01")
    stream, _ = scorer.stream("fixture", "2026-01-01")
    assert [d.emitted_research_alert for d in scorer.decisions(snapshots, scores, stream, state)] == [True, False, False, True]
    before = copy.deepcopy(state.to_dict())
    with pytest.raises(ValueError, match="out-of-order"):
        scorer.decisions(snapshots[:1], scores[:1], stream, state)
    assert before == state.to_dict()


def test_duplicate_json_keys_are_rejected(tmp_path):
    path = tmp_path / "invalid.json"
    path.write_text('{"features":1,"features":2}')
    with pytest.raises(ValueError, match="Duplicate JSON key"):
        load_json(path)
