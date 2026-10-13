"""Real PostgreSQL checks. Each test uses an isolated schema, never existing evidence."""
import copy
from dataclasses import asdict
import os
import uuid

import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo
import pytest

from drivepulse.prediction.__main__ import fixture_telemetry
from drivepulse.prediction.model import ARTIFACT_ROOT, SnapshotScorer, drive_id, load_json
from drivepulse.storage.database import connect, migrate
from drivepulse.storage.repository import ImportConflict, PredictionRepository
from drivepulse.mcp.postgres import PostgresBackend


@pytest.fixture
def database():
    url = os.environ.get("DRIVEPULSE_TEST_DATABASE_URL")
    if not url:
        pytest.skip("Set DRIVEPULSE_TEST_DATABASE_URL for real PostgreSQL integration checks")
    schema = "test_" + uuid.uuid4().hex
    with psycopg.connect(url, autocommit=True) as conn:
        conn.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
    isolated = make_conninfo(url, options=f"-c search_path={schema}")
    try:
        migrate(isolated)
        migrate(isolated)
        yield isolated
    finally:
        with psycopg.connect(url, autocommit=True) as conn:
            conn.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))


@pytest.fixture(scope="module")
def scorer():
    return SnapshotScorer()


def fixture_import(repository, scorer, records=None, **extra):
    return repository.import_snapshots(records or load_json(ARTIFACT_ROOT / "fixture/snapshots.json"),
        source_id="labelled-fixture", source_kind="fixture", provenance={"label": "partial recovered verification fixture"},
        scorer=scorer, initialization_date="2026-01-01", **extra)


def test_full_fixture_persistence_retrieval_and_repeat_without_scoring(database, scorer, monkeypatch):
    repository = PredictionRepository(database)
    records = load_json(ARTIFACT_ROOT / "fixture/snapshots.json")
    imported = fixture_import(repository, scorer, telemetry=fixture_telemetry())
    assert imported["predictions"] == imported["snapshots"] == imported["alert_decisions"] == 581
    assert imported["telemetry"] == 220
    def unexpected(*args, **kwargs):
        raise AssertionError("Repeated import or stored read triggered inference")
    monkeypatch.setattr(scorer, "score", unexpected)
    repeated = fixture_import(repository, scorer, telemetry=fixture_telemetry())
    assert all(repeated[k] == 0 for k in ["predictions", "snapshots", "alert_decisions", "telemetry"])
    monkeypatch.setattr(SnapshotScorer, "__init__", unexpected)
    expected = load_json(ARTIFACT_ROOT / "fixture/expected_outputs.json")
    for row, saved in zip(records, expected):
        stored = repository.prediction(drive_id(row["serial_number"]), row["prediction_date"], source_id="labelled-fixture")
        assert stored["source_kind"] == "fixture"
        assert stored["prediction"]["snapshot_id"] == stored["snapshot"]["snapshot_id"]
        assert abs(stored["prediction"]["uncalibrated_score"] - saved["uncalibrated_score"]) <= 1e-12
        for k in ["threshold", "threshold_crossing", "emitted_research_alert", "suppressed_by_cooldown"]:
            assert stored["alert_decision"][k] == saved[k]
        assert stored["explanation_status"] == "not_available"
    case = load_json(ARTIFACT_ROOT / "fixture/cases.json")[0]
    history = repository.telemetry(drive_id(case["serial_number"]), source_id="labelled-fixture", through_date=case["anchor_date"], days=31)
    assert history and all(r["record"]["history_origin"].startswith("recovered_fixture_partial") for r in history)
    assert repository.prediction("unknown", source_id="labelled-fixture") is None


def test_conflicting_snapshot_and_telemetry_roll_back(database, scorer):
    repository = PredictionRepository(database)
    records = load_json(ARTIFACT_ROOT / "fixture/single_snapshot.json")
    fixture_import(repository, scorer, records, telemetry=fixture_telemetry()[:1])
    conflicting = copy.deepcopy(records)
    conflicting[0]["features"]["smart_197_pending_sectors_raw"] += 1
    with pytest.raises(ImportConflict, match="feature_snapshots"):
        fixture_import(repository, scorer, conflicting)
    bad_raw = fixture_telemetry()[:1]
    bad_raw[0]["smart_5_raw"] += 1
    with pytest.raises(ImportConflict, match="telemetry"):
        fixture_import(repository, scorer, records, telemetry=bad_raw)
    with connect(database) as conn:
        assert conn.execute("SELECT count(*) AS n FROM predictions").fetchone()["n"] == 1
        with pytest.raises(psycopg.errors.RaiseException, match="immutable"):
            conn.execute("UPDATE predictions SET uncalibrated_score=0")


def test_batch_state_restart_and_out_of_order_rollback(database, scorer):
    repository = PredictionRepository(database)
    records = load_json(ARTIFACT_ROOT / "fixture/snapshots.json")
    fixture_import(repository, scorer, records[:100])
    fixture_import(PredictionRepository(database), scorer, records[100:])
    expected = load_json(ARTIFACT_ROOT / "fixture/expected_outputs.json")
    for r, e in zip(records, expected):
        stored = repository.prediction(drive_id(r["serial_number"]), r["prediction_date"], source_id="labelled-fixture")
        assert stored["alert_decision"]["emitted_research_alert"] == e["emitted_research_alert"]
    earlier = copy.deepcopy(records[:1])
    earlier[0]["prediction_date"] = "2026-01-01"
    # Some fixtures already contain January 1: choose a guaranteed new historical date instead.
    earlier[0]["prediction_date"] = "2025-12-31"
    with connect(database) as conn:
        before = conn.execute("SELECT state FROM alert_streams").fetchone()["state"]
    with pytest.raises(ValueError, match="precedes|out-of-order"):
        fixture_import(repository, scorer, earlier)
    with connect(database) as conn:
        assert conn.execute("SELECT state FROM alert_streams").fetchone()["state"] == before
        assert conn.execute("SELECT count(*) AS n FROM predictions").fetchone()["n"] == 581


def test_unknown_cooldown_and_independent_policy_stream(database, scorer):
    repository = PredictionRepository(database)
    records = load_json(ARTIFACT_ROOT / "fixture/single_snapshot.json")
    known = fixture_import(repository, scorer, records)
    unknown = repository.import_snapshots(records, source_id="labelled-fixture", source_kind="fixture",
        provenance={"label": "partial recovered verification fixture"}, scorer=scorer)
    assert unknown["predictions"] == 0 and unknown["alert_decisions"] == 1
    asset = drive_id(records[0]["serial_number"])
    with pytest.raises(ValueError, match="Multiple alert streams"):
        repository.prediction(asset, source_id="labelled-fixture")
    a = repository.prediction(asset, source_id="labelled-fixture", stream_id=known["stream_id"])
    b = repository.prediction(asset, source_id="labelled-fixture", stream_id=unknown["stream_id"])
    assert a["prediction"] == b["prediction"]
    assert b["alert_decision"]["emitted_research_alert"] is None


def test_invalid_telemetry_and_outcomes_rejected(database, scorer):
    repository = PredictionRepository(database)
    raw = fixture_telemetry()[:1]
    raw[0]["failure_date"] = "2026-03-15"
    with pytest.raises(ValueError, match="without outcomes"):
        fixture_import(repository, scorer, telemetry=raw)
    raw = fixture_telemetry()[:1]
    raw[0]["smart_5_raw"] = 1.5
    with pytest.raises(ValueError, match="BIGINT"):
        fixture_import(repository, scorer, telemetry=raw)


def test_mcp_reads_exact_stored_context_without_inference(database, scorer, monkeypatch):
    repository = PredictionRepository(database)
    records = load_json(ARTIFACT_ROOT / "fixture/single_snapshot.json")
    imported = fixture_import(repository, scorer, records, telemetry=fixture_telemetry())
    backend = PostgresBackend(database, source_id="labelled-fixture", demo_date=records[0]["prediction_date"], stream_id=imported["stream_id"])
    def unexpected(*args, **kwargs):
        raise AssertionError("Read loaded inference")
    monkeypatch.setattr(SnapshotScorer, "__init__", unexpected)
    asset = drive_id(records[0]["serial_number"])
    prediction = backend.failure_prediction(asset, None)
    assert prediction.found and prediction.source_kind == "fixture"
    assert prediction.uncalibrated_score is not None and prediction.risk_score is None
    assert prediction.prediction_id and prediction.snapshot_sha256
    explanation = backend.explain_prediction(asset, None, 5)
    assert not explanation.found and explanation.prediction_id == prediction.prediction_id
    assert backend.smart_history(asset, [5, 197], 31).found
    assert backend.model_performance(records[0]["features"]["model"]).threshold == prediction.threshold
    with pytest.raises(ValueError, match="after"):
        backend.failure_prediction(asset, "2099-01-01")


def test_explanation_requires_exact_prediction_snapshot_hashes(database, scorer):
    repository = PredictionRepository(database)
    records = load_json(ARTIFACT_ROOT / "fixture/single_snapshot.json")
    imported = fixture_import(repository, scorer, records)
    stored = repository.prediction(drive_id(records[0]["serial_number"]), source_id="labelled-fixture")
    p, s = stored["prediction"], stored["snapshot"]
    with connect(database) as conn:
        with pytest.raises(psycopg.errors.ForeignKeyViolation):
            conn.execute("INSERT INTO explanation_references VALUES (%s,%s,%s,%s,%s,%s,%s)",
                         ("invalid", p["prediction_id"], s["snapshot_id"], p["model_sha256"], "wrong-hash", "future-method", "future-reference"))


def test_changed_migration_checksum_is_rejected(database, monkeypatch):
    with connect(database) as conn:
        conn.execute("UPDATE schema_migrations SET sha256='incorrect'")
    with pytest.raises(ValueError, match="Applied migration changed"):
        migrate(database)
