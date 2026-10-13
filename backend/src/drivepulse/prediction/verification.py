"""Verify repository scoring against saved results and independent fixture anchors."""
from dataclasses import asdict
import copy
import math

import numpy as np
import pandas as pd

from .handoff.generation.portable_fixture_oracle import expected_features
from .handoff.inference.runtime import CooldownState
from .model import ARTIFACT_ROOT, SnapshotScorer, digest, load_json


def verify():
    scorer = SnapshotScorer()
    records = load_json(ARTIFACT_ROOT / "fixture/snapshots.json")
    expected = load_json(ARTIFACT_ROOT / "fixture/expected_outputs.json")
    snapshots = scorer.snapshots(records)
    scores = scorer.score(snapshots)
    assert len(scores) == len(expected) == 581
    assert scorer.runtime.classifiers["LightGBM"].num_trees() == 246
    assert scorer.runtime.classifiers["LightGBM"].pandas_categorical == [scorer.runtime.models]
    error = max(abs(p.uncalibrated_score - e["uncalibrated_score"]) for p, e in zip(scores, expected))
    assert error <= 1e-12
    stream_id, _ = scorer.stream("verification", "2026-01-01")
    state = scorer.new_state("2026-01-01")
    decisions = scorer.decisions(snapshots, scores, stream_id, state)
    for decision, saved in zip(decisions, expected):
        for name in ["threshold", "threshold_crossing", "emitted_research_alert", "suppressed_by_cooldown", "research_policy_id"]:
            assert asdict(decision)[name] == saved[name], name
    restored = scorer.new_state("2026-01-01")
    batched = []
    for i in range(0, len(scores), 37):
        batched.extend(scorer.decisions(snapshots[i:i+37], scores[i:i+37], stream_id, restored))
        restored = CooldownState.from_dict(restored.to_dict())
    assert decisions == batched
    assert all(d.emitted_research_alert is None for d in scorer.decisions(snapshots, scores, stream_id))
    mapping = load_json(ARTIFACT_ROOT / "contracts/raw_telemetry.json")["raw_to_readable"]
    lookup = {(r["serial_number"], r["prediction_date"]): r for r in records}
    cases = {c["case_id"]: c for c in load_json(ARTIFACT_ROOT / "fixture/cases.json")}
    anchors = load_json(ARTIFACT_ROOT / "fixture/authoritative_raw_checks.json")
    for group in load_json(ARTIFACT_ROOT / "fixture/recovered_anchor_histories.json"):
        case = cases[group["case_id"]]
        anchors.append({**lookup[(case["serial_number"], case["anchor_date"])], "observations": group["observations"]})
    for anchor in anchors:
        oracle = expected_features(pd.DataFrame(anchor["observations"]), anchor["prediction_date"], mapping, anchor["features"]["model"])
        for name in scorer.runtime.features:
            actual = anchor["features"][name]
            if name == "model":
                assert actual == oracle[name]
            else:
                assert np.isclose(np.nan if actual is None else actual, oracle[name], rtol=1e-7, atol=1e-6, equal_nan=True), name
    rejected = []
    for kind in ["label", "extra_feature", "numeric_string", "infinity", "boolean", "bad_history", "time_not_date", "duplicate", "unsupported_model", "fractional_count"]:
        bad = copy.deepcopy(records[:1])
        if kind == "label": bad[0]["failure_within_7d"] = 1
        elif kind == "extra_feature": bad[0]["features"]["smart_191_raw"] = 0
        elif kind == "numeric_string": bad[0]["features"]["smart_197_pending_sectors_raw"] = "0"
        elif kind == "infinity": bad[0]["features"]["smart_197_pending_sectors_raw"] = math.inf
        elif kind == "boolean": bad[0]["features"]["smart_197_pending_sectors_raw"] = True
        elif kind == "bad_history": bad[0]["features"]["history_days_available"] = 0
        elif kind == "time_not_date": bad[0]["prediction_date"] += "T01:00:00"
        elif kind == "duplicate": bad += bad
        elif kind == "unsupported_model": bad[0]["features"]["model"] = "unsupported"
        else: bad[0]["features"]["has_7d_history"] = 0.5
        try:
            scorer.snapshots(bad)
        except (TypeError, ValueError):
            rejected.append(kind)
        else:
            raise AssertionError(f"Accepted {kind}")
    null = copy.deepcopy(records[:1])
    null[0]["features"]["smart_197_pending_sectors_raw"] = None
    assert math.isfinite(scorer.score(scorer.snapshots(null))[0].uncalibrated_score)
    # Saved explanation identity only. No new contributions are calculated.
    for e in load_json(ARTIFACT_ROOT / "documentation/existing_explanation_examples.json"):
        assert digest(lookup[(e["serial_number"], e["prediction_date"])]["features"]) == e["snapshot_sha256"]
    return {"status": "PASS", "manifest_files": len(scorer.manifest["files"]), "trees": 246,
            "features": 79, "fixture_snapshots": len(scores), "fixture_drives": len(cases),
            "max_score_absolute_error": error, "independent_feature_anchors": len(anchors),
            "feature_tolerance": {"rtol": 1e-7, "atol": 1e-6}, "score_tolerance": 1e-12,
            "policy_parity": True, "restored_state_batch_parity": True, "invalid_inputs_rejected": rejected,
            "raw_history": "PARTIAL recovered fixtures plus four authoritative anchors", "new_SHAP": False}
