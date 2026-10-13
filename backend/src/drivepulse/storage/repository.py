"""Transactional, repeat-safe imports. Score evidence and alert streams are separate."""
from dataclasses import asdict
from datetime import date

from psycopg import sql
from psycopg.types.json import Jsonb

from drivepulse.prediction.model import ARTIFACT_ROOT, SnapshotScorer, digest, drive_id, load_json
from drivepulse.prediction.handoff.inference.runtime import CooldownState
from .database import connect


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
    allowed = raw | {"serial_number", "date", "model", "capacity_bytes", "source_file", "source_quarter", "history_origin"}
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
        for key in raw | ({"capacity_bytes"} & set(r)):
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

    def import_snapshots(self, records, *, source_id, source_kind, provenance, telemetry=(), initialization_date=None, scorer=None):
        if not source_id or source_kind not in {"fixture", "historical_demo"} or not isinstance(provenance, dict) or not provenance:
            raise ValueError("Explicit source identifier, kind and provenance required")
        scorer = scorer or SnapshotScorer()
        snapshots = scorer.snapshots(records)
        validate_telemetry(telemetry, scorer)
        stream_id, configuration = scorer.stream(source_id, initialization_date)
        counts = {"snapshots": 0, "predictions": 0, "telemetry": 0, "alert_decisions": 0}
        with connect(self.url) as conn:
            # Bounded offline imports serialize state updates, including overlapping sources.
            conn.execute("SELECT pg_advisory_xact_lock(7017002)")
            immutable(conn, "sources", "source_id", {"source_id": source_id, "kind": source_kind, "provenance": provenance})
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
                counts["telemetry"] += immutable(conn, "telemetry", "telemetry_id", {
                    "telemetry_id": digest([source_id, asset, r["date"], r]), "source_id": source_id,
                    "drive_id": asset, "observation_date": date.fromisoformat(r["date"]), "record": r})
            missing = []
            predictions = {}
            for s in snapshots:
                existing = conn.execute("SELECT record FROM predictions WHERE snapshot_id=%s AND model_sha256=%s AND contract_sha256=%s",
                                        (s.snapshot_id, scorer.identity["sha256"], scorer.runtime.contract_sha256)).fetchone()
                if existing:
                    from drivepulse.prediction.model import Prediction
                    predictions[s.snapshot_id] = Prediction(**existing["record"])
                else:
                    missing.append(s)
            if missing:
                for p in scorer.score(missing):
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
                decisions = scorer.decisions(pending, [predictions[s.snapshot_id] for s in pending], stream_id, state)
                for d in decisions:
                    counts["alert_decisions"] += immutable(conn, "alert_decisions", "decision_id", {
                        "decision_id": d.decision_id, "prediction_id": d.prediction_id, "stream_id": stream_id, "record": asdict(d)})
                if state is not None:
                    conn.execute("UPDATE alert_streams SET state=%s WHERE stream_id=%s", (Jsonb(state.to_dict()), stream_id))
        return {**counts, "source_id": source_id, "source_kind": source_kind, "stream_id": stream_id}

    def prediction(self, asset, prediction_date=None, *, source_id, stream_id=None, prediction_id=None):
        # Source-scoped read. Multiple model versions/streams require explicit selection, never an arbitrary LIMIT 1.
        with connect(self.url) as conn:
            rows = conn.execute("""SELECT p.record, f.record AS snapshot, src.kind, src.provenance
                FROM predictions p JOIN feature_snapshots f USING(snapshot_id)
                JOIN source_snapshots ss USING(snapshot_id) JOIN sources src USING(source_id)
                WHERE f.drive_id=%s AND ss.source_id=%s AND (%s::date IS NULL OR f.prediction_date=%s::date)
                AND (%s::text IS NULL OR p.prediction_id=%s)
                ORDER BY f.prediction_date DESC""", (asset, source_id, prediction_date, prediction_date, prediction_id, prediction_id)).fetchall()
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
            return {"prediction": row["record"], "snapshot": row["snapshot"], "source_id": source_id,
                    "source_kind": row["kind"], "provenance": row["provenance"],
                    "alert_decision": decisions[0]["record"] if decisions else None,
                    "explanation": None, "explanation_status": "not_available"}

    def telemetry(self, asset, *, source_id, through_date, days=30):
        if not 1 <= days <= 90:
            raise ValueError("Telemetry window must be 1..90 calendar days")
        with connect(self.url) as conn:
            return conn.execute("""SELECT t.record, s.kind AS source_kind, s.provenance FROM telemetry t
                JOIN sources s USING(source_id) WHERE drive_id=%s AND source_id=%s
                AND observation_date BETWEEN %s::date - (%s - 1) AND %s::date ORDER BY observation_date""",
                (asset, source_id, through_date, days, through_date)).fetchall()
