"""Explicit native TreeSHAP preparation from stored snapshots; never a chat read path."""
import math

import lightgbm
import numpy as np
from scipy.special import expit

from .model import SnapshotScorer, digest
from .handoff.inference.score_snapshots import frames
from drivepulse.storage.database import connect
from drivepulse.storage.repository import ImportConflict, immutable

DEMO_SOURCE = "DrivePulse_demo_2026-05-15_v2"
DEMO_DATE = "2026-05-15"
METHOD = "native-lightgbm-tree-shap-v1"
MARGIN_ATOL = 1e-8
SCORE_ATOL = 1e-12


def stored_rows(conn, source_id=DEMO_SOURCE, prediction_date=DEMO_DATE):
    if source_id != DEMO_SOURCE or prediction_date != DEMO_DATE:
        raise ValueError("Preparation is restricted to the 266 fixed-date May-15 demo predictions")
    dataset = conn.execute("SELECT demo_date FROM datasets WHERE source_id=%s", (source_id,)).fetchone()
    if not dataset or dataset["demo_date"].isoformat() != DEMO_DATE:
        raise ValueError("Import the fixed-date demo before preparing explanations")
    rows = conn.execute("""SELECT p.prediction_id, p.snapshot_id, p.model_sha256, p.contract_sha256,
        p.uncalibrated_score, p.record AS prediction, f.drive_id, f.prediction_date,
        f.pipeline_version, f.snapshot_sha256, f.record AS snapshot
        FROM predictions p JOIN feature_snapshots f USING(snapshot_id)
        JOIN source_snapshots ss USING(snapshot_id)
        WHERE ss.source_id=%s AND f.prediction_date=%s::date ORDER BY p.prediction_id""", (source_id, prediction_date)).fetchall()
    if len(rows) != 266 or len({r["drive_id"] for r in rows}) != 266:
        raise ValueError("Expected exactly 266 distinct stored demo predictions/drives")
    return rows


def calculate(rows, scorer=None):
    scorer = scorer or SnapshotScorer(inference_only=True)
    if lightgbm.__version__ != "4.6.0":
        raise ValueError("Native explanation preparation requires LightGBM 4.6.0")
    native = scorer.runtime.classifiers["LightGBM"]
    if native.feature_name() != scorer.runtime.features or native.pandas_categorical != [scorer.runtime.models]:
        raise ValueError("Native feature/category order mismatch")
    inputs = []
    for row in rows:
        p, s = row["prediction"], row["snapshot"]
        expected = {
            "prediction_id": row["prediction_id"], "snapshot_id": row["snapshot_id"], "drive_id": row["drive_id"],
            "prediction_date": DEMO_DATE, "model_id": scorer.identity["model_id"], "model_version": scorer.identity["model_version"],
            "model_sha256": scorer.identity["sha256"], "contract_sha256": scorer.runtime.contract_sha256,
            "pipeline_version": scorer.pipeline, "uncalibrated_score": row["uncalibrated_score"], "horizon_days": 7,
        }
        if any(p.get(k) != v for k, v in expected.items()) or row["model_sha256"] != expected["model_sha256"] or row["contract_sha256"] != expected["contract_sha256"]:
            raise ValueError("Stored prediction does not match its model/snapshot contract")
        if (s["snapshot_id"] != row["snapshot_id"] or s["drive_id"] != row["drive_id"] or s["prediction_date"] != DEMO_DATE
                or s["pipeline_version"] != scorer.pipeline or row["pipeline_version"] != scorer.pipeline
                or s["snapshot_sha256"] != row["snapshot_sha256"] or digest(s["features"]) != row["snapshot_sha256"]):
            raise ValueError("Stored feature snapshot reference/checksum mismatch")
        inputs.append({"serial_number": s["serial_number"], "prediction_date": DEMO_DATE, "features": s["features"]})
    _, feature_frame = frames(inputs, scorer.runtime)
    validated = scorer.runtime.validate(feature_frame)
    native_inputs = scorer.runtime._lightgbm_input(validated)
    terms = np.asarray(native.predict(native_inputs, pred_contrib=True, num_threads=4))
    margins = np.asarray(native.predict(native_inputs, raw_score=True, num_threads=4))
    if terms.shape != (len(rows), 80) or margins.shape != (len(rows),) or not np.isfinite(terms).all() or not np.isfinite(margins).all():
        raise ValueError("Expected 79 finite contributions plus one finite baseline per prediction")
    records = []
    for row, contribution, margin in zip(rows, terms, margins):
        baseline = float(contribution[-1])
        reconstructed = baseline + math.fsum(float(x) for x in contribution[:-1])
        margin_error = abs(reconstructed - float(margin))
        score_error = abs(float(expit(reconstructed)) - row["uncalibrated_score"])
        if margin_error > MARGIN_ATOL or score_error > SCORE_ATOL:
            raise ValueError("Explanation fails raw-margin/stored-score reconstruction")
        features = [{"feature": name, "feature_index": index, "feature_value": row["snapshot"]["features"][name],
                     "shap_value": float(contribution[index])} for index, name in enumerate(scorer.runtime.features)]
        identity = [row["prediction_id"], row["snapshot_id"], row["snapshot_sha256"], row["model_sha256"], scorer.pipeline, METHOD]
        records.append({
            "explanation_id": digest(identity), "prediction_id": row["prediction_id"], "snapshot_id": row["snapshot_id"],
            "snapshot_sha256": row["snapshot_sha256"], "drive_id": row["drive_id"], "prediction_date": DEMO_DATE,
            "model_id": scorer.identity["model_id"], "model_version": scorer.identity["model_version"],
            "model_sha256": row["model_sha256"], "contract_sha256": row["contract_sha256"], "pipeline_version": scorer.pipeline,
            "method": METHOD, "library_version": lightgbm.__version__, "output_scale": "raw_log_odds",
            "baseline": baseline, "raw_margin": float(margin), "contribution_sum": math.fsum(f["shap_value"] for f in features),
            "stored_uncalibrated_score": row["uncalibrated_score"], "reconstructed_uncalibrated_score": float(expit(reconstructed)),
            "margin_reconstruction_abs_error": margin_error, "score_reconstruction_abs_error": score_error,
            "margin_tolerance": MARGIN_ATOL, "score_tolerance": SCORE_ATOL,
            "categorical_encoding": {"model": scorer.runtime.models}, "features": features,
            "interpretation": "Model-output attribution in raw log-odds; not probability points, SMART units, physical failure causes or maintenance actions",
        })
    return records


def prepare(url, *, source_id=DEMO_SOURCE, prediction_date=DEMO_DATE, scorer=None):
    with connect(url) as conn:
        conn.execute("SELECT pg_advisory_xact_lock(7017003)")
        rows = stored_rows(conn, source_id, prediction_date)
        records = calculate(rows, scorer)
        added = 0
        for record in records:
            checksum = digest(record)
            added += immutable(conn, "prediction_explanations", "explanation_id", {
                "explanation_id": record["explanation_id"], "prediction_id": record["prediction_id"],
                "snapshot_id": record["snapshot_id"], "snapshot_sha256": record["snapshot_sha256"],
                "model_sha256": record["model_sha256"], "pipeline_version": record["pipeline_version"],
                "method": record["method"], "output_scale": record["output_scale"], "payload_sha256": checksum, "record": record})
            # Reuse the existing exact-reference table, now pointing to a persisted local payload.
            immutable(conn, "explanation_references", "explanation_id", {
                "explanation_id": record["explanation_id"], "prediction_id": record["prediction_id"],
                "snapshot_id": record["snapshot_id"], "model_sha256": record["model_sha256"], "snapshot_sha256": record["snapshot_sha256"],
                "method": METHOD, "payload_reference": "prediction_explanations:" + record["explanation_id"]})
        return {"source_id": source_id, "prediction_date": prediction_date, "verified_explanations": len(records),
                "inserted": added, "unchanged": len(records) - added, "features_per_explanation": 79,
                "max_margin_abs_error": max(r["margin_reconstruction_abs_error"] for r in records),
                "max_stored_score_abs_error": max(r["score_reconstruction_abs_error"] for r in records),
                "margin_tolerance": MARGIN_ATOL, "score_tolerance": SCORE_ATOL, "output_scale": "raw_log_odds"}
