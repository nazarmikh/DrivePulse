"""Transactional, repeat-safe imports. Score evidence and alert streams are separate."""
from dataclasses import asdict
from datetime import date

from psycopg import sql
from psycopg.types.json import Jsonb

from drivepulse.prediction.model import ARTIFACT_ROOT, SnapshotScorer, digest, drive_id, load_json
from drivepulse.prediction.handoff.inference.runtime import CooldownState
from .database import connect

FORBIDDEN_EVIDENCE_KEYS = {
    "failure", "failure_date", "recorded_failure_date", "failure_within_7d", "future_observed",
    "case_curation_label", "genuinely_missed_in_original_operational_Q2_evaluation", "known7day_followup",
    "date_selection_rule", "comparison_selection_rule", "date_shortlist", "case_outcomes",
    "day_miss_not_equivalent_to_whole_event_miss", "no_recorded_failure_not_never_failed",
}


def ensure_application_evidence(value):
    if isinstance(value, dict):
        if set(value) & FORBIDDEN_EVIDENCE_KEYS:
            raise ValueError("Evaluation/curation data cannot enter application evidence")
        for item in value.values():
            ensure_application_evidence(item)
    elif isinstance(value, (list, tuple)):
        for item in value:
            ensure_application_evidence(item)
    elif isinstance(value, str) and "evaluation_only/" in value.replace("\\", "/"):
        raise ValueError("Evaluation-only references cannot enter application evidence")


class ImportConflict(ValueError):
    """An existing immutable key has different content."""


def immutable(conn, table, key, values):
    columns = list(values)
    params = [Jsonb(v) if isinstance(v, (dict, list)) else v for v in values.values()]
    statement = sql.SQL("INSERT INTO {} ({}) VALUES ({}) ON CONFLICT DO NOTHING").format(
        sql.Identifier(table), sql.SQL(",").join(map(sql.Identifier, columns)),
        sql.SQL(",").join(sql.Placeholder() for _ in columns))
    inserted = conn.execute(statement, params).rowcount
    actual = conn.execute(sql.SQL("SELECT {} FROM {} WHERE {} = %s").format(
        sql.SQL(",").join(map(sql.Identifier, columns)), sql.Identifier(table), sql.Identifier(key)),
        (values[key],)).fetchone()
    if actual is None or any(actual[k] != v for k, v in values.items()):
        raise ImportConflict(f"Conflicting immutable {table} record: {values[key]}")
    return inserted


def validate_telemetry(records, scorer):
    contract = load_json(ARTIFACT_ROOT / "contracts/raw_telemetry.json")
    raw = {c["name"] for c in contract["raw_columns"]}
    allowed = raw | {"smart_191_raw", "serial_number", "date", "model", "capacity_bytes", "source_file", "source_quarter", "history_origin"}
    seen = set()
    for r in records:
        if not isinstance(r, dict) or not raw.union({"serial_number", "date", "model"}) <= set(r) or set(r) - allowed:
            raise ValueError("Telemetry must contain metadata and all 15 nullable raw SMART columns, without outcomes")
        serial = r["serial_number"]
        if not isinstance(serial, str) or not serial.strip() or serial != serial.strip():
            raise ValueError("Invalid telemetry serial")
        if not isinstance(r["date"], str) or date.fromisoformat(r["date"]).isoformat() != r["date"]:
            raise ValueError("Telemetry requires an ISO calendar date")
        if r["model"] not in scorer.runtime.models:
            raise ValueError("Unsupported telemetry hardware")
        for key in raw | ({"capacity_bytes", "smart_191_raw"} & set(r)):
            value = r[key]
            if value is not None and (type(value) is not int or not -(2**63) <= value < 2**63):
                raise ValueError(f"Nullable BIGINT required: {key}")
        for key in {"source_file", "source_quarter", "history_origin"} & set(r):
            if not isinstance(r[key], str) or not r[key].strip():
                raise ValueError(f"Nonempty provenance string required: {key}")
        key = (serial, r["date"])
        if key in seen:
            raise ValueError("Duplicate telemetry drive/date")
        seen.add(key)


class PredictionRepository:
    def __init__(self, url):
        self.url = url

    def import_snapshots(self, records, *, source_id, source_kind, provenance, telemetry=(), initialization_date=None, scorer=None, _demo=None):
        if not source_id or source_kind not in {"fixture", "historical_demo"} or not isinstance(provenance, dict) or not provenance:
            raise ValueError("Explicit source identifier, kind and provenance required")
        ensure_application_evidence(provenance)
        ensure_application_evidence(records)
        scorer = scorer or SnapshotScorer()
        snapshots = scorer.snapshots(records)
        validate_telemetry(telemetry, scorer)
        stream_id, configuration = scorer.stream(source_id, initialization_date)
        saved_predictions = None
        if _demo is not None:
            from drivepulse.prediction.demo import APPLICATION_FILES, validate_demo
            validate_demo(_demo)
            if initialization_date is not None:
                raise ValueError("A saved demo status cannot initialize reconstructed cooldown state")
            snapshots = _demo.snapshots(scorer)
            saved_predictions = {r["serial_number"]: r for r in _demo.tables[APPLICATION_FILES[5]]}
            configuration.update({"mode": "saved_operational_status_only", "saved_cold_start": "2026-04-01",
                                  "operational_file": "application/operational_emissions.parquet"})
            stream_id = digest(configuration)
        counts = {"snapshots": 0, "predictions": 0, "telemetry": 0, "alert_decisions": 0}
        if _demo is not None:
            counts.update({"visible_telemetry": 0, "warmup_telemetry": 0})
        with connect(self.url) as conn:
            # Bounded offline imports serialize state updates, including overlapping sources.
            conn.execute("SELECT pg_advisory_xact_lock(7017002)")
            if _demo is None and conn.execute("SELECT 1 FROM datasets WHERE source_id=%s", (source_id,)).fetchone():
                raise ValueError("Verified datasets require the archive importer; no reconstructed replay")
            immutable(conn, "sources", "source_id", {"source_id": source_id, "kind": source_kind, "provenance": provenance})
            if _demo is not None:
                from drivepulse.prediction.demo import DEMO_DATE, VISIBLE_START, WARMUP_DATE
                immutable(conn, "datasets", "source_id", {"source_id": source_id, "dataset_id": _demo.dataset_id,
                    "archive_sha256": _demo.archive_sha256, "manifest_sha256": _demo.manifest_sha256,
                    "demo_date": date.fromisoformat(DEMO_DATE), "visible_start": date.fromisoformat(VISIBLE_START),
                    "visible_end": date.fromisoformat(DEMO_DATE), "warmup_start": date.fromisoformat(WARMUP_DATE),
                    "warmup_end": date.fromisoformat(WARMUP_DATE)})
            versions = [("model", scorer.identity["sha256"], scorer.identity),
                        ("pipeline", scorer.runtime.contract_sha256, scorer.runtime.contract),
                        ("policy", scorer.policy_sha256, scorer.policy),
                        ("package", digest(scorer.manifest), scorer.manifest)]
            for kind, checksum, metadata in versions:
                immutable(conn, "artifact_versions", "version_id", {"version_id": f"{kind}:{checksum}", "kind": kind, "metadata": metadata})
            for s in snapshots:
                immutable(conn, "drives", "drive_id", {"drive_id": s.drive_id, "serial_number": s.serial_number, "model": s.features["model"]})
                counts["snapshots"] += immutable(conn, "feature_snapshots", "snapshot_id", {
                    "snapshot_id": s.snapshot_id, "drive_id": s.drive_id, "prediction_date": date.fromisoformat(s.prediction_date),
                    "pipeline_version": s.pipeline_version, "snapshot_sha256": s.snapshot_sha256, "record": asdict(s)})
                conn.execute("INSERT INTO source_snapshots VALUES (%s,%s) ON CONFLICT DO NOTHING", (source_id, s.snapshot_id))
            for r in telemetry:
                asset = drive_id(r["serial_number"])
                immutable(conn, "drives", "drive_id", {"drive_id": asset, "serial_number": r["serial_number"], "model": r["model"]})
                values = {
                    "telemetry_id": digest([source_id, asset, r["date"], r]), "source_id": source_id,
                    "drive_id": asset, "observation_date": date.fromisoformat(r["date"]), "record": r}
                if _demo is not None:
                    values["observation_scope"] = "warmup" if r["date"] == WARMUP_DATE else "visible"
                added = immutable(conn, "telemetry", "telemetry_id", values)
                counts["telemetry"] += added
                if _demo is not None:
                    counts[values["observation_scope"] + "_telemetry"] += added
            missing = []
            predictions = {}
            for s in snapshots:
                existing = conn.execute("SELECT record FROM predictions WHERE snapshot_id=%s AND model_sha256=%s AND contract_sha256=%s",
                                        (s.snapshot_id, scorer.identity["sha256"], scorer.runtime.contract_sha256)).fetchone()
                if existing:
                    from drivepulse.prediction.model import Prediction
                    predictions[s.snapshot_id] = Prediction(**existing["record"])
                    if saved_predictions is not None:
                        saved = saved_predictions[s.serial_number]
                        if existing["record"]["prediction_id"] != saved["prediction_id"] or existing["record"]["uncalibrated_score"] != saved["uncalibrated_score"]:
                            raise ImportConflict("Stored prediction differs from exported immutable score")
                else:
                    missing.append(s)
            if missing:
                for s, p in zip(missing, scorer.score(missing)):
                    if saved_predictions is not None:
                        from dataclasses import replace
                        saved = saved_predictions[s.serial_number]
                        if abs(p.uncalibrated_score - saved["uncalibrated_score"]) > 1e-12:
                            raise ValueError("Saved demo score differs from frozen native inference")
                        p = replace(p, prediction_id=saved["prediction_id"], uncalibrated_score=saved["uncalibrated_score"])
                    counts["predictions"] += immutable(conn, "predictions", "prediction_id", {
                        "prediction_id": p.prediction_id, "snapshot_id": p.snapshot_id, "model_sha256": p.model_sha256,
                        "contract_sha256": p.contract_sha256, "uncalibrated_score": p.uncalibrated_score, "record": asdict(p)})
                    predictions[p.snapshot_id] = p
            conn.execute("INSERT INTO alert_streams VALUES (%s,%s,%s,%s) ON CONFLICT DO NOTHING",
                         (stream_id, source_id, Jsonb(configuration), None if initialization_date is None else Jsonb(scorer.new_state(initialization_date).to_dict())))
            stream = conn.execute("SELECT configuration,state FROM alert_streams WHERE stream_id=%s FOR UPDATE", (stream_id,)).fetchone()
            if stream["configuration"] != configuration:
                raise ImportConflict("Alert stream configuration mismatch")
            pending = [s for s in snapshots if not conn.execute("SELECT 1 FROM alert_decisions WHERE prediction_id=%s AND stream_id=%s",
                                                              (predictions[s.snapshot_id].prediction_id, stream_id)).fetchone()]
            if pending:
                state = None if stream["state"] is None else CooldownState.from_dict(stream["state"])
                if _demo is None:
                    decision_records = [asdict(d) for d in scorer.decisions(pending, [predictions[s.snapshot_id] for s in pending], stream_id, state)]
                else:
                    operational = {r["serial_number"]: r for r in _demo.tables[APPLICATION_FILES[4]]}
                    from drivepulse.prediction.demo import json_record
                    decision_records = []
                    for s in pending:
                        p, saved = predictions[s.snapshot_id], saved_predictions[s.serial_number]
                        decision_records.append({"decision_id": digest([p.prediction_id, stream_id]), "prediction_id": p.prediction_id,
                            "stream_id": stream_id, "research_policy_id": saved["research_policy_id"], "policy_sha256": scorer.policy_sha256,
                            "research_policy_version": saved["research_policy_version"], "threshold": saved["family_threshold"],
                            "threshold_crossing": saved["research_flagged"],
                            "emitted_research_alert": operational[s.serial_number]["emitted_operational_research_alert"],
                            "suppressed_by_cooldown": None, "status_origin": "saved_operational_emissions",
                            "operational_provenance": json_record(operational[s.serial_number])})
                for record in decision_records:
                    counts["alert_decisions"] += immutable(conn, "alert_decisions", "decision_id", {
                        "decision_id": record["decision_id"], "prediction_id": record["prediction_id"], "stream_id": stream_id, "record": record})
                if state is not None:
                    conn.execute("UPDATE alert_streams SET state=%s WHERE stream_id=%s", (Jsonb(state.to_dict()), stream_id))
            if _demo is not None:
                from drivepulse.prediction.demo import json_record
                counts["drive_metadata"] = counts["observable_notes"] = 0
                for row in _demo.tables[APPLICATION_FILES[0]]:
                    record = json_record(row)
                    ensure_application_evidence(record)
                    # Composite immutable key: validate manually without inventing an ID for exported metadata.
                    asset = drive_id(row["serial_number"])
                    inserted = conn.execute("INSERT INTO dataset_drive_metadata VALUES (%s,%s,%s,%s) ON CONFLICT DO NOTHING",
                                            (source_id, asset, row["metadata_observed_date"], Jsonb(record))).rowcount
                    actual = conn.execute("SELECT record FROM dataset_drive_metadata WHERE source_id=%s AND drive_id=%s", (source_id, asset)).fetchone()
                    if actual["record"] != record:
                        raise ImportConflict("Conflicting observed drive metadata")
                    counts["drive_metadata"] += inserted
                for row in _demo.tables[APPLICATION_FILES[3]]:
                    record = json_record(row)
                    ensure_application_evidence(record)
                    s = next(s for s in snapshots if s.serial_number == row["serial_number"])
                    p = predictions[s.snapshot_id]
                    counts["observable_notes"] += immutable(conn, "observable_notes", "note_id", {
                        "note_id": digest([source_id, p.prediction_id, "observable_notes"]), "source_id": source_id,
                        "prediction_id": p.prediction_id, "snapshot_id": s.snapshot_id, "record": record})
        return {**counts, "source_id": source_id, "source_kind": source_kind, "stream_id": stream_id}

    def import_demo(self, path, *, scorer=None):
        from drivepulse.prediction.demo import APPLICATION_FILES, json_record, load_demo
        package = load_demo(path)
        telemetry = [json_record(r) for name in [APPLICATION_FILES[6], APPLICATION_FILES[2]] for r in package.tables[name]]
        return self.import_snapshots(package.snapshot_records(), source_id=package.dataset_id, source_kind="historical_demo",
            provenance=package.source_provenance, telemetry=telemetry, scorer=scorer, _demo=package)

    def prediction(self, asset, prediction_date=None, *, source_id, stream_id=None, prediction_id=None, snapshot_id=None):
        # Source-scoped read. Multiple model versions/streams require explicit selection, never an arbitrary LIMIT 1.
        with connect(self.url) as conn:
            rows = conn.execute("""SELECT p.record, f.record AS snapshot, src.kind, src.provenance
                FROM predictions p JOIN feature_snapshots f USING(snapshot_id)
                JOIN source_snapshots ss USING(snapshot_id) JOIN sources src USING(source_id)
                WHERE f.drive_id=%s AND ss.source_id=%s AND (%s::date IS NULL OR f.prediction_date=%s::date)
                AND (%s::text IS NULL OR p.prediction_id=%s)
                AND (%s::text IS NULL OR f.snapshot_id=%s)
                ORDER BY f.prediction_date DESC""", (asset, source_id, prediction_date, prediction_date, prediction_id, prediction_id, snapshot_id, snapshot_id)).fetchall()
            if not rows:
                return None
            selected = [r for r in rows if r["record"]["prediction_date"] == rows[0]["record"]["prediction_date"]]
            if len(selected) != 1:
                raise ValueError("Multiple stored versions; select an exact prediction identifier")
            row = selected[0]
            decisions = conn.execute("""SELECT d.record FROM alert_decisions d JOIN alert_streams s USING(stream_id)
                WHERE d.prediction_id=%s AND s.source_id=%s AND (%s::text IS NULL OR d.stream_id=%s)""",
                (row["record"]["prediction_id"], source_id, stream_id, stream_id)).fetchall()
            if len(decisions) > 1:
                raise ValueError("Multiple alert streams; specify stream_id")
            explanation = conn.execute("""SELECT explanation_id FROM prediction_explanations
                WHERE prediction_id=%s AND snapshot_id=%s AND snapshot_sha256=%s AND model_sha256=%s
                AND pipeline_version=%s AND method='native-lightgbm-tree-shap-v1'""",
                (row["record"]["prediction_id"], row["record"]["snapshot_id"], row["snapshot"]["snapshot_sha256"],
                 row["record"]["model_sha256"], row["record"]["pipeline_version"])).fetchone()
            return {"prediction": row["record"], "snapshot": row["snapshot"], "source_id": source_id,
                    "source_kind": row["kind"], "provenance": row["provenance"],
                    "alert_decision": decisions[0]["record"] if decisions else None,
                    "explanation": None, "explanation_status": "available" if explanation else "not_available",
                    "explanation_id": None if explanation is None else explanation["explanation_id"]}

    def explanation(self, prediction, snapshot):
        """Exact immutable reference lookup; no model loading or contribution calculation."""
        with connect(self.url) as conn:
            row = conn.execute("""SELECT record,payload_sha256 FROM prediction_explanations
                WHERE prediction_id=%s AND snapshot_id=%s AND snapshot_sha256=%s AND model_sha256=%s
                AND pipeline_version=%s AND method='native-lightgbm-tree-shap-v1'""",
                (prediction["prediction_id"], snapshot["snapshot_id"], snapshot["snapshot_sha256"],
                 prediction["model_sha256"], prediction["pipeline_version"])).fetchone()
        if row is None:
            return None
        record = row["record"]
        expected = {"prediction_id": prediction["prediction_id"], "snapshot_id": prediction["snapshot_id"],
                    "snapshot_sha256": snapshot["snapshot_sha256"], "drive_id": prediction["drive_id"],
                    "prediction_date": prediction["prediction_date"], "model_sha256": prediction["model_sha256"],
                    "model_id": prediction["model_id"],
                    "model_version": prediction["model_version"], "contract_sha256": prediction["contract_sha256"],
                    "pipeline_version": prediction["pipeline_version"], "output_scale": "raw_log_odds"}
        if any(record.get(k) != v for k, v in expected.items()) or digest(record) != row["payload_sha256"]:
            return None
        terms = record.get("features", [])
        if (len(terms) != 79 or [t.get("feature_index") for t in terms] != list(range(79))
                or len({t.get("feature") for t in terms}) != 79
                or digest({t["feature"]: t["feature_value"] for t in terms}) != snapshot["snapshot_sha256"]):
            return None
        import math
        if any(type(t.get("shap_value")) is not float or not math.isfinite(t["shap_value"]) for t in terms):
            return None
        total_contribution = math.fsum(t["shap_value"] for t in terms)
        reconstructed = record["baseline"] + total_contribution
        sigmoid = 1 / (1 + math.exp(-reconstructed)) if reconstructed >= 0 else math.exp(reconstructed) / (1 + math.exp(reconstructed))
        if (abs(reconstructed - record["raw_margin"]) > 1e-8 or abs(sigmoid - prediction["uncalibrated_score"]) > 1e-12
                or abs(total_contribution - record["contribution_sum"]) > 1e-8
                or record["stored_uncalibrated_score"] != prediction["uncalibrated_score"]):
            return None
        return record

    def dataset(self, source_id):
        with connect(self.url) as conn:
            return conn.execute("SELECT * FROM datasets WHERE source_id=%s", (source_id,)).fetchone()

    def drive_evidence(self, asset, prediction_date, *, source_id, stream_id=None, snapshot_id=None):
        stored = self.prediction(asset, prediction_date, source_id=source_id, stream_id=stream_id, snapshot_id=snapshot_id)
        if stored is None:
            return None
        with connect(self.url) as conn:
            metadata = conn.execute("SELECT record FROM dataset_drive_metadata WHERE source_id=%s AND drive_id=%s AND observed_date<=%s::date",
                                    (source_id, asset, prediction_date)).fetchone()
            notes = conn.execute("SELECT record FROM observable_notes WHERE source_id=%s AND prediction_id=%s AND snapshot_id=%s",
                                 (source_id, stored["prediction"]["prediction_id"], stored["snapshot"]["snapshot_id"])).fetchone()
        return {"prediction_id": stored["prediction"]["prediction_id"], "snapshot_id": stored["snapshot"]["snapshot_id"],
                "snapshot_sha256": stored["snapshot"]["snapshot_sha256"], "drive_metadata": None if metadata is None else metadata["record"],
                "observable_notes": None if notes is None else notes["record"], "source_kind": stored["source_kind"], "provenance": stored["provenance"]}

    def telemetry(self, asset, *, source_id, through_date, days=30, include_warmup=False):
        if not 1 <= days <= 90:
            raise ValueError("Telemetry window must be 1..90 calendar days")
        with connect(self.url) as conn:
            return conn.execute("""SELECT t.record, s.kind AS source_kind, s.provenance FROM telemetry t
                JOIN sources s USING(source_id) WHERE drive_id=%s AND source_id=%s
                AND (observation_scope='visible' OR %s)
                AND observation_date BETWEEN %s::date - (%s - 1) AND %s::date ORDER BY observation_date""",
                (asset, source_id, include_warmup, through_date, days, through_date)).fetchall()
