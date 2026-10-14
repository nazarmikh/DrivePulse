"""Application adapter around the byte-preserved, frozen research handoff."""
from dataclasses import dataclass, asdict
from datetime import date
import hashlib
import json
from pathlib import Path

import pandas as pd

from .handoff.inference.runtime import CooldownState, FrozenScorer
from .handoff.inference.score_snapshots import frames

ARTIFACT_ROOT = Path(__file__).parent / "handoff"


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def digest(value):
    return hashlib.sha256(canonical(value).encode("utf-8")).hexdigest()


def load_json(path):
    def reject_constant(value):
        raise ValueError(f"Nonstandard JSON number: {value}")

    def unique_pairs(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError(f"Duplicate JSON key: {key}")
            result[key] = value
        return result

    return json.loads(Path(path).read_text(encoding="utf-8"),
                      parse_constant=reject_constant, object_pairs_hook=unique_pairs)


def verify_artifacts(root=ARTIFACT_ROOT, *, inference_only=False):
    manifest = load_json(root / "manifest.json")
    names = manifest["files"] if not inference_only else (
        "inference/contract.json", "inference/runtime.py", "inference/score_snapshots.py",
        "contracts/feature_schema.json", "models/identity.json", "models/environment.json",
        "models/lightgbm_toshiba_cutoff_correct_v1.txt", "policy/research_operational_0p5.json",
    )
    for name in names:
        expected = manifest["files"][name]
        path = (root / name).resolve()
        if not path.is_relative_to(root.resolve()):
            raise ValueError("Artifact path escapes handoff directory")
        body = path.read_bytes()
        if len(body) != expected["bytes"] or hashlib.sha256(body).hexdigest() != expected["sha256"]:
            raise ValueError(f"Artifact checksum mismatch: {name}")
    return manifest


@dataclass(frozen=True)
class Snapshot:
    snapshot_id: str
    drive_id: str
    serial_number: str
    prediction_date: str
    pipeline_version: str
    snapshot_sha256: str
    features: dict


@dataclass(frozen=True)
class Prediction:
    prediction_id: str
    snapshot_id: str
    drive_id: str
    prediction_date: str
    model_id: str
    model_version: str
    model_sha256: str
    contract_sha256: str
    pipeline_version: str
    uncalibrated_score: float
    horizon_days: int = 7


@dataclass(frozen=True)
class AlertDecision:
    decision_id: str
    prediction_id: str
    stream_id: str
    research_policy_id: str
    policy_sha256: str
    threshold: float
    threshold_crossing: bool
    emitted_research_alert: bool | None
    suppressed_by_cooldown: bool | None


def drive_id(serial):
    return digest(["drive", serial])


class SnapshotScorer:
    def __init__(self, *, inference_only=False):
        self.manifest = verify_artifacts(inference_only=inference_only)
        self.identity = load_json(ARTIFACT_ROOT / "models/identity.json")
        self.policy = load_json(ARTIFACT_ROOT / "policy/research_operational_0p5.json")
        self.policy_sha256 = hashlib.sha256((ARTIFACT_ROOT / "policy/research_operational_0p5.json").read_bytes()).hexdigest()
        self.runtime = FrozenScorer(ARTIFACT_ROOT / "inference/contract.json", num_threads=4)
        self.pipeline = self.runtime.contract["pipeline_version"]
        if self.policy["model_sha256"] != self.identity["sha256"] or self.policy["thresholds"] != self.runtime.contract["thresholds"][self.policy["operating_point"]]:
            raise ValueError("Policy/model identity mismatch")

    def snapshots(self, records):
        metadata, features = frames(records, self.runtime)
        self.runtime.validate(features)
        result = []
        for row in records:
            serial = row["serial_number"]
            if serial != serial.strip():
                raise ValueError("Serial numbers must not contain surrounding whitespace")
            checksum = digest(row["features"])
            identifier = digest([drive_id(serial), row["prediction_date"], self.pipeline, checksum])
            result.append(Snapshot(identifier, drive_id(serial), serial, row["prediction_date"], self.pipeline, checksum, dict(row["features"])))
        return result

    def score(self, snapshots):
        # Scores depend on features/model only. No policy or cooldown fields are stored here.
        _, features = frames([{"serial_number": s.serial_number, "prediction_date": s.prediction_date, "features": s.features} for s in snapshots], self.runtime)
        x = self.runtime.validate(features)
        native = self.runtime.classifiers["LightGBM"]
        scores = native.predict(self.runtime._lightgbm_input(x), num_threads=4)
        result = []
        for snapshot, score in zip(snapshots, scores):
            if not 0 <= float(score) <= 1:
                raise ValueError("Model produced invalid score")
            identifier = digest([snapshot.snapshot_id, self.identity["sha256"], self.runtime.contract_sha256])
            result.append(Prediction(identifier, snapshot.snapshot_id, snapshot.drive_id, snapshot.prediction_date,
                                     self.identity["model_id"], self.identity["model_version"], self.identity["sha256"],
                                     self.runtime.contract_sha256, self.pipeline, float(score)))
        return result

    def stream(self, source_id, initialization_date=None):
        if initialization_date is not None and date.fromisoformat(initialization_date).isoformat() != initialization_date:
            raise ValueError("Initialization must be an ISO calendar date")
        value = {"source_id": source_id, "model_sha256": self.identity["sha256"],
                 "contract_sha256": self.runtime.contract_sha256, "pipeline_version": self.pipeline,
                 "research_policy_id": self.policy["policy_id"], "policy_sha256": self.policy_sha256,
                 "initialization_date": initialization_date}
        return digest(value), value

    def new_state(self, initialization_date):
        return CooldownState(initialization_date, self.policy["operating_point"], self.runtime.contract_sha256)

    def decisions(self, snapshots, predictions, stream_id, state=None):
        if len(snapshots) != len(predictions) or any(s.snapshot_id != p.snapshot_id for s, p in zip(snapshots, predictions)):
            raise ValueError("Predictions must match the supplied snapshots")
        for p in predictions:
            if p.model_sha256 != self.identity["sha256"] or p.contract_sha256 != self.runtime.contract_sha256:
                raise ValueError("Prediction belongs to another model/contract")
        daily = pd.DataFrame([{"model": s.features["model"], "operating_point": self.policy["operating_point"],
                               "contract_sha256": p.contract_sha256,
                               "daily_alert": p.uncalibrated_score >= self.policy["thresholds"][s.features["model"]]}
                              for s, p in zip(snapshots, predictions)])
        output = None
        if state is not None:
            metadata = pd.DataFrame([{"serial_number": s.serial_number, "prediction_date": s.prediction_date} for s in snapshots])
            output = state.apply(metadata, daily)
        return [AlertDecision(digest([p.prediction_id, stream_id]), p.prediction_id, stream_id,
                              self.policy["policy_id"], self.policy_sha256, self.policy["thresholds"][s.features["model"]],
                              bool(daily.daily_alert.iloc[i]), None if output is None else bool(output.emitted_alert.iloc[i]),
                              None if output is None else bool(output.suppressed_by_cooldown.iloc[i]))
                for i, (s, p) in enumerate(zip(snapshots, predictions))]
