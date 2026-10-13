"""Read a verified versioned directory through an exact application allowlist, preserving Arrow types.

Archive hashes are historical provenance; directory hashes validate current bytes. Neither evaluation data nor curation
rules become application records. Saved emissions are imported, never replayed.
"""
from dataclasses import dataclass
from datetime import date
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from .model import ARTIFACT_ROOT, SnapshotScorer, Snapshot, Prediction, digest, drive_id, load_json

APPLICATION_FILES = (
    "application/drives.parquet", "application/feature_snapshots.parquet",
    "application/feature_warmup.parquet", "application/observable_case_notes.parquet",
    "application/operational_emissions.parquet", "application/predictions.parquet",
    "application/telemetry.parquet",
)
DATASET_ID = "DrivePulse_demo_2026-05-15_v2"
DATASET_ROOT = Path(__file__).parent / "datasets" / DATASET_ID
DEMO_DATE = "2026-05-15"
VISIBLE_START = "2026-04-16"
WARMUP_DATE = "2026-04-15"
RAW_NAMES = ["smart_3_raw", "smart_4_raw", "smart_5_raw", "smart_9_raw", "smart_12_raw", "smart_192_raw",
             "smart_193_raw", "smart_194_raw", "smart_196_raw", "smart_197_raw", "smart_198_raw", "smart_199_raw",
             "smart_220_raw", "smart_222_raw", "smart_226_raw", "smart_191_raw"]
BASE_COLUMNS = {
    APPLICATION_FILES[0]: {"serial_number", "model", "capacity_bytes", "source_quarter", "source_file", "metadata_observed_date"},
    APPLICATION_FILES[2]: {"serial_number", "date", "model", "capacity_bytes", "source_quarter", "source_file", *RAW_NAMES},
    APPLICATION_FILES[3]: {"serial_number", "prediction_date", "history_days_available", "pending_sector_state", "reallocated_sector_state",
                          "recent_load_cycle_delta7d", "temperature_raw", "description_is_physical_failure_diagnosis"},
    APPLICATION_FILES[4]: {"serial_number", "prediction_date", "emitted_operational_research_alert", "cold_start", "continuous_through_months", "state_source"},
    APPLICATION_FILES[5]: {"serial_number", "prediction_date", "snapshot_id", "prediction_id", "model_id", "model_version", "model_sha256",
                          "feature_pipeline_version", "uncalibrated_score", "horizon_days", "research_policy_id", "research_policy_version", "family_threshold", "research_flagged"},
}
BASE_COLUMNS[APPLICATION_FILES[6]] = BASE_COLUMNS[APPLICATION_FILES[2]]


def iso(value):
    if type(value) is not date:
        raise ValueError("Arrow DATE32 calendar date required")
    return value.isoformat()


def nonempty(value):
    return isinstance(value, str) and bool(value.strip()) and value == value.strip()


def json_record(row):
    return {k: iso(v) if type(v) is date else v for k, v in row.items()}


@dataclass
class DemoPackage:
    dataset_id: str
    archive_sha256: str
    manifest_sha256: str
    tables: dict
    identity: dict
    policy: dict
    features: list
    source_provenance: dict
    verified_files: int

    def snapshot_records(self):
        return [{"serial_number": r["serial_number"], "prediction_date": iso(r["prediction_date"]),
                 "features": {name: r[name] for name in self.features}}
                for r in self.tables["application/feature_snapshots.parquet"]]

    def snapshots(self, scorer):
        validated = scorer.snapshots(self.snapshot_records())
        return [Snapshot(r["snapshot_id"], s.drive_id, s.serial_number, s.prediction_date,
                         s.pipeline_version, s.snapshot_sha256, s.features)
                for r, s in zip(self.tables["application/feature_snapshots.parquet"], validated)]


def _schema(table, expected, name):
    if table.column_names != list(expected):
        raise ValueError(f"Unexpected application columns/order: {name}")
    if any(table.schema.field(k).type != v for k, v in expected.items()):
        raise ValueError(f"Unexpected Arrow logical types: {name}")


def load_demo(path=DATASET_ROOT):
    root = Path(path)
    manifest_body = (root / "manifest.json").read_bytes()
    manifest = json.loads(manifest_body)
    allowed_fields = {"dataset_id", "demo_date", "visible_dates", "warmup_dates", "source_table", "source_table_version", "saved_scores_path", "saved_features_path", "format", "files", "artifact_references", "historical_archive_sha256", "historical_manifest_sha256"}
    if set(manifest) != allowed_fields or manifest["format"] != "drivepulse-unpacked-dataset-v1":
        raise ValueError("Unexpected dataset manifest fields; curation/evaluation forbidden")
    if manifest["dataset_id"] != DATASET_ID or manifest["demo_date"] != DEMO_DATE:
        raise ValueError("Unsupported demo dataset/version")
    if manifest["visible_dates"] != [VISIBLE_START, DEMO_DATE] or manifest["warmup_dates"] != [WARMUP_DATE, WARMUP_DATE]:
        raise ValueError("Unexpected exploration/warm-up boundaries")
    if manifest["source_table"] != "workspace.default.backblaze_toshiba_silver" or type(manifest["source_table_version"]) is not int or manifest["source_table_version"] != 3:
        raise ValueError("Unexpected demo source provenance")
    actual = {p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()}
    if set(manifest["files"]) != set(APPLICATION_FILES) or actual != set(APPLICATION_FILES) | {"manifest.json"}:
        raise ValueError("Dataset files must match the explicit application allowlist")
    references = {"contracts/feature_schema.json", "contracts/raw_telemetry.json", "models/identity.json", "models/lightgbm_toshiba_cutoff_correct_v1.txt", "policy/research_operational_0p5.json"}
    if set(manifest["artifact_references"]) != references:
        raise ValueError("Unexpected model/contracts/policy references")
    for base, entries in [(root, manifest["files"]), (ARTIFACT_ROOT, manifest["artifact_references"])]:
        for name, expected in entries.items():
            target = base / name
            if target.is_symlink():
                raise ValueError("Dataset symlinks forbidden")
            payload = target.read_bytes()
            if len(payload) != expected["bytes"] or hashlib.sha256(payload).hexdigest() != expected["sha256"]:
                raise ValueError(f"Demo checksum mismatch: {name}")
    feature_contract = load_json(ARTIFACT_ROOT / "contracts/feature_schema.json")
    tables = {n: pq.read_table(pa.BufferReader((root / n).read_bytes())) for n in APPLICATION_FILES}
    string, integer, double, boolean, day = pa.string(), pa.int64(), pa.float64(), pa.bool_(), pa.date32()
    raw = load_json(ARTIFACT_ROOT / "contracts/raw_telemetry.json")["raw_to_readable"]
    telemetry_schema = {"serial_number": string, "date": day, "model": string, "capacity_bytes": integer,
                        "source_quarter": string, "source_file": string, **{n: integer for n in raw}, "smart_191_raw": integer}
    types = {"string": string, "int": pa.int32(), "bigint": integer, "double": double}
    fields = feature_contract["ordered_features"]
    features = [f["name"] for f in fields]
    schemas = {
        APPLICATION_FILES[0]: {"serial_number": string, "model": string, "capacity_bytes": integer,
                              "source_quarter": string, "source_file": string, "metadata_observed_date": day},
        APPLICATION_FILES[1]: {"serial_number": string, "prediction_date": day, "snapshot_id": string,
                              "feature_pipeline_version": string, **{f["name"]: types[f["type"]] for f in fields}},
        APPLICATION_FILES[2]: telemetry_schema,
        APPLICATION_FILES[3]: {"serial_number": string, "prediction_date": day, "history_days_available": integer,
                              "pending_sector_state": string, "reallocated_sector_state": string,
                              "recent_load_cycle_delta7d": double, "temperature_raw": double,
                              "description_is_physical_failure_diagnosis": boolean},
        APPLICATION_FILES[4]: {"serial_number": string, "prediction_date": day, "emitted_operational_research_alert": boolean,
                              "cold_start": string, "continuous_through_months": boolean, "state_source": string},
        APPLICATION_FILES[5]: {"serial_number": string, "prediction_date": day, "snapshot_id": string, "prediction_id": string,
                              "model_id": string, "model_version": string, "model_sha256": string,
                              "feature_pipeline_version": string, "uncalibrated_score": double, "horizon_days": integer,
                              "research_policy_id": string, "research_policy_version": string,
                              "family_threshold": double, "research_flagged": boolean},
        APPLICATION_FILES[6]: telemetry_schema,
    }
    for name, schema in schemas.items():
        _schema(tables[name], schema, name)
    records = {n: t.to_pylist() for n, t in tables.items()}
    identity = load_json(ARTIFACT_ROOT / "models/identity.json")
    policy = load_json(ARTIFACT_ROOT / "policy/research_operational_0p5.json")
    provenance = {
        "dataset_manifest_sha256": hashlib.sha256(manifest_body).hexdigest(),
        "dataset_format": manifest["format"],
        "dataset_id": DATASET_ID, "archive_sha256": manifest["historical_archive_sha256"],
        "demo_date": DEMO_DATE, "visible_dates": [VISIBLE_START, DEMO_DATE],
        "warmup_dates": [WARMUP_DATE, WARMUP_DATE],
        "source_table": manifest["source_table"], "source_table_version": manifest["source_table_version"],
        "saved_scores_path": manifest["saved_scores_path"], "saved_features_path": manifest["saved_features_path"],
        "label": "Outcome-curated fixed-date investigation sample; not a representative fleet",
        "all_flags_scope": "All flags in saved eligible scoring population; not every possible raw-fleet drive",
        "score_semantics": "Uncalibrated seven-day score; no maintenance recommendation",
    }
    package = DemoPackage(DATASET_ID, provenance["archive_sha256"], manifest["historical_manifest_sha256"],
                          records, identity, policy, features, provenance, len(manifest["files"]))
    validate_demo(package)
    return package


def validate_demo(package):
    """Semantic checks apply on every import, including an identical retry."""
    if set(package.tables) != set(APPLICATION_FILES):
        raise ValueError("Application dataset must match the allowlist; evaluation data is forbidden")
    for name, rows in package.tables.items():
        allowed = BASE_COLUMNS.get(name, {"serial_number", "prediction_date", "snapshot_id", "feature_pipeline_version", *package.features})
        if any(set(r) != allowed for r in rows):
            raise ValueError(f"Application evidence columns outside allowlist: {name}")
    drives = package.tables[APPLICATION_FILES[0]]
    models = package.policy["thresholds"]
    by_drive = {r["serial_number"]: r for r in drives}
    if len(drives) != 266 or len(by_drive) != 266:
        raise ValueError("Expected 266 unique demo drives")
    for r in drives:
        if not nonempty(r["serial_number"]) or r["model"] not in models or iso(r["metadata_observed_date"]) != DEMO_DATE:
            raise ValueError("Invalid drive metadata/as-of date")
    aligned = {}
    for name in [APPLICATION_FILES[1], APPLICATION_FILES[3], APPLICATION_FILES[4], APPLICATION_FILES[5]]:
        rows = package.tables[name]
        lookup = {r["serial_number"]: r for r in rows}
        if len(rows) != 266 or set(lookup) != set(by_drive):
            raise ValueError(f"Drive/reference alignment mismatch: {name}")
        if any(iso(r["prediction_date"]) != DEMO_DATE for r in rows):
            raise ValueError("Predictions, notes and statuses must use historical today")
        aligned[name] = lookup
    snapshots, predictions = aligned[APPLICATION_FILES[1]], aligned[APPLICATION_FILES[5]]
    if len({r["snapshot_id"] for r in snapshots.values()}) != 266 or len({r["prediction_id"] for r in predictions.values()}) != 266:
        raise ValueError("Duplicate exported snapshot/prediction IDs")
    for serial, s in snapshots.items():
        p, operational, note = predictions[serial], aligned[APPLICATION_FILES[4]][serial], aligned[APPLICATION_FILES[3]][serial]
        if not nonempty(s["snapshot_id"]) or not nonempty(p["prediction_id"]) or p["snapshot_id"] != s["snapshot_id"] or s["model"] != by_drive[serial]["model"]:
            raise ValueError("Invalid exported prediction/snapshot reference")
        checks = {"model_id": package.identity["model_id"], "model_version": package.identity["model_version"],
                  "model_sha256": package.identity["sha256"], "feature_pipeline_version": package.identity["serving_representation"],
                  "horizon_days": 7, "research_policy_id": package.policy["policy_id"],
                  "research_policy_version": package.policy["upstream_policy_version"], "family_threshold": models[s["model"]]}
        if any(p[k] != v for k, v in checks.items()) or s["feature_pipeline_version"] != checks["feature_pipeline_version"]:
            raise ValueError("Model/pipeline/policy reference mismatch")
        score = p["uncalibrated_score"]
        if type(score) is not float or not np.isfinite(score) or not 0 <= score <= 1 or type(p["research_flagged"]) is not bool or p["research_flagged"] != (score >= p["family_threshold"]):
            raise ValueError("Invalid saved score/threshold crossing")
        if type(operational["emitted_operational_research_alert"]) is not bool or operational["cold_start"] != "2026-04-01" or operational["continuous_through_months"] is not True or not nonempty(operational["state_source"]):
            raise ValueError("Invalid saved operational provenance")
        if operational["emitted_operational_research_alert"] and not p["research_flagged"]:
            raise ValueError("Saved emission without threshold crossing")
        if note["history_days_available"] != s["history_days_available"] or note["description_is_physical_failure_diagnosis"] is not False:
            raise ValueError("Observable note inconsistent with snapshot")
    if sum(p["research_flagged"] for p in predictions.values()) != 246 or sum(r["emitted_operational_research_alert"] for r in aligned[APPLICATION_FILES[4]].values()) != 31:
        raise ValueError("Unexpected flag/emission totals")
    for model in models:
        if sum(not predictions[s]["research_flagged"] for s in by_drive if by_drive[s]["model"] == model) != 10:
            raise ValueError("Expected ten below-threshold comparisons per family")
    seen = set()
    for name, scope, count in [(APPLICATION_FILES[6], "visible", 7779), (APPLICATION_FILES[2], "warmup", 261)]:
        rows = package.tables[name]
        if len(rows) != count:
            raise ValueError(f"Unexpected {scope} telemetry count")
        for r in rows:
            serial, day = r["serial_number"], iso(r["date"])
            if serial not in by_drive or r["model"] != by_drive[serial]["model"] or (serial, day) in seen:
                raise ValueError("Invalid telemetry reference or duplicate observation")
            if not (VISIBLE_START <= day <= DEMO_DATE if scope == "visible" else day == WARMUP_DATE):
                raise ValueError("Telemetry outside its advertised window")
            for key, value in r.items():
                if key.startswith("smart_") or key == "capacity_bytes":
                    if value is not None and (type(value) is not int or not -(2**63) <= value < 2**63):
                        raise ValueError("Nullable INT64 measurement required")
            seen.add((serial, day))
    if {serial for serial, day in seen if day == DEMO_DATE} != set(by_drive):
        raise ValueError("Missing observed historical-today telemetry")


def verify_demo(package, scorer=None):
    """Offline verification only: no inference in stored reads, no production generator."""
    scorer = scorer or SnapshotScorer()
    snapshots = package.snapshots(scorer)
    scores = scorer.score(snapshots)
    saved = {r["serial_number"]: r for r in package.tables[APPLICATION_FILES[5]]}
    error = max(abs(p.uncalibrated_score - saved[s.serial_number]["uncalibrated_score"]) for s, p in zip(snapshots, scores))
    if error > 1e-12:
        raise ValueError("Saved demo score differs from frozen native inference")
    if any((p.uncalibrated_score >= saved[s.serial_number]["family_threshold"]) != saved[s.serial_number]["research_flagged"] for s, p in zip(snapshots, scores)):
        raise ValueError("Frozen native threshold crossings differ from saved flags")
    from .handoff.generation.portable_fixture_oracle import expected_features
    mapping = load_json(ARTIFACT_ROOT / "contracts/raw_telemetry.json")["raw_to_readable"]
    histories = pd.DataFrame(package.tables[APPLICATION_FILES[2]] + package.tables[APPLICATION_FILES[6]])
    histories["date"] = pd.to_datetime(histories["date"])
    for snapshot in snapshots:
        expected = expected_features(histories[histories.serial_number.eq(snapshot.serial_number)], DEMO_DATE, mapping, snapshot.features["model"])
        for name, actual in snapshot.features.items():
            matches = actual == expected[name] if name == "model" else np.isclose(np.nan if actual is None else actual, expected[name], rtol=1e-7, atol=1e-6, equal_nan=True)
            if not matches:
                raise ValueError(f"Source-to-feature mismatch: {snapshot.serial_number}/{name}")
    return {"status": "PASS", "dataset_id": package.dataset_id, "manifest_files": package.verified_files,
            "drives": 266, "snapshots": 266, "predictions": 266, "flagged": 246, "comparisons": 20,
            "visible_telemetry": 7779, "warmup_telemetry": 261, "missing_visible_observations": 201,
            "saved_emitted_alerts": 31, "source_feature_comparisons": 266, "score_max_abs_error": error,
            "score_tolerance": 1e-12, "feature_rtol": 1e-7, "feature_atol": 1e-6,
            "operational_state": "saved statuses only; no resumable cooldown state reconstructed"}
