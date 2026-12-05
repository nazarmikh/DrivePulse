"""Fixed-date demo checks against the dataset and real isolated PostgreSQL schemas."""
import copy
from datetime import date
import hashlib
import json
import os
from pathlib import Path
import uuid
import shutil

import pytest
pytest.importorskip("pyarrow", reason="Install the demo extra for Parquet integration checks")
import pyarrow as pa
import pyarrow.parquet as pq
import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo
from mcp import Client

from drivepulse.prediction.demo import APPLICATION_FILES, DATASET_ID, DATASET_ROOT, load_demo, verify_demo
from drivepulse.prediction.model import SnapshotScorer, drive_id
from drivepulse.storage.database import connect, migrate
from drivepulse.storage.repository import ImportConflict, PredictionRepository
from drivepulse.mcp.postgres import PostgresBackend
from drivepulse.mcp.server import build_server


@pytest.fixture(scope="module")
def dataset():
    assert DATASET_ROOT.is_dir(), "Versioned demo data must ship with the application"
    return DATASET_ROOT


@pytest.fixture(scope="module")
def package(dataset):
    return load_demo(dataset)


@pytest.fixture(scope="module")
def scorer():
    return SnapshotScorer()


def schema_url():
    url = os.environ.get("DRIVEPULSE_TEST_DATABASE_URL")
    if not url:
        pytest.skip("Set DRIVEPULSE_TEST_DATABASE_URL for real local PostgreSQL tests")
    schema = "demo_" + uuid.uuid4().hex
    with psycopg.connect(url, autocommit=True) as conn:
        conn.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
    return url, schema, make_conninfo(url, options=f"-c search_path={schema}")


def drop_schema(url, schema):
    with psycopg.connect(url, autocommit=True) as conn:
        conn.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))


@pytest.fixture(scope="module")
def seeded(dataset, scorer):
    url, schema, isolated = schema_url()
    try:
        migrate(isolated)
        migrate(isolated)
        repo = PredictionRepository(isolated)
        imported = repo.import_demo(dataset, scorer=scorer)
        yield isolated, repo, imported
    finally:
        drop_schema(url, schema)


def rewrite_dataset(path, destination, changes):
    # Directory mutation retains the same adversarial integrity/column tests.
    shutil.copytree(path, destination)
    manifest = json.loads((destination / "manifest.json").read_text())
    for name, body in changes.items():
        target = destination / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(body)
        if name == "manifest.json":
            manifest = json.loads(body)
        else:
            manifest["files"][name] = {"sha256": hashlib.sha256(body).hexdigest(), "bytes": len(body)}
    (destination / "manifest.json").write_text(json.dumps(manifest))
    return destination


def parquet_bytes(table):
    buffer = pa.BufferOutputStream()
    pq.write_table(table, buffer)
    return buffer.getvalue().to_pybytes()


def test_dataset_verifies_all_features_scores_and_types(package, scorer):
    result = verify_demo(package, scorer)
    assert result["manifest_files"] == 7 and result["source_feature_comparisons"] == 266
    assert result["score_max_abs_error"] <= 1e-12
    for r in package.tables[APPLICATION_FILES[1]]:
        assert type(r["prediction_date"]) is date
        assert type(r["history_days_available"]) is int
    assert any(r["days_since_last_increase_30d__smart_5_reallocated_sectors_raw"] is None for r in package.tables[APPLICATION_FILES[1]])


def test_initial_counts_and_identical_repeat_do_not_score_or_replay(seeded, dataset, scorer, monkeypatch):
    _, repo, imported = seeded
    assert imported["snapshots"] == imported["predictions"] == imported["alert_decisions"] == 266
    assert imported["visible_telemetry"] == 7779 and imported["warmup_telemetry"] == 261
    assert imported["drive_metadata"] == imported["observable_notes"] == 266
    def unexpected(*args, **kwargs):
        raise AssertionError("Repeat import or saved status reconstruction triggered inference/replay")
    monkeypatch.setattr(scorer, "score", unexpected)
    monkeypatch.setattr(scorer, "decisions", unexpected)
    repeated = repo.import_demo(dataset, scorer=scorer)
    assert all(repeated[k] == 0 for k in ["snapshots", "predictions", "alert_decisions", "telemetry", "visible_telemetry", "warmup_telemetry", "drive_metadata", "observable_notes"])


def test_saved_records_preserve_references_scores_and_status_provenance(seeded, package):
    url, repo, imported = seeded
    snapshots = {r["serial_number"]: r for r in package.tables[APPLICATION_FILES[1]]}
    operations = {r["serial_number"]: r for r in package.tables[APPLICATION_FILES[4]]}
    emitted = 0
    for p in package.tables[APPLICATION_FILES[5]]:
        stored = repo.prediction(drive_id(p["serial_number"]), "2026-05-15", source_id=DATASET_ID,
                                snapshot_id=p["snapshot_id"], prediction_id=p["prediction_id"], stream_id=imported["stream_id"])
        prediction, decision = stored["prediction"], stored["alert_decision"]
        assert prediction["prediction_id"] == p["prediction_id"] and prediction["snapshot_id"] == p["snapshot_id"]
        assert prediction["uncalibrated_score"] == p["uncalibrated_score"]
        assert prediction["pipeline_version"] == p["feature_pipeline_version"]
        assert prediction["model_version"] == p["model_version"] and prediction["model_sha256"] == p["model_sha256"]
        assert decision["threshold_crossing"] == p["research_flagged"] and decision["threshold"] == p["family_threshold"]
        assert decision["research_policy_id"] == p["research_policy_id"]
        assert decision["emitted_research_alert"] == operations[p["serial_number"]]["emitted_operational_research_alert"]
        assert decision["operational_provenance"]["state_source"] == operations[p["serial_number"]]["state_source"]
        assert decision["suppressed_by_cooldown"] is None and stored["explanation_status"] == "not_available"
        assert not {"research_policy_id", "threshold", "emitted_research_alert"} & prediction.keys()
        for name in package.features:
            assert stored["snapshot"]["features"][name] == snapshots[p["serial_number"]][name]
            assert type(stored["snapshot"]["features"][name]) is type(snapshots[p["serial_number"]][name])
        emitted += decision["emitted_research_alert"]
    assert emitted == 31
    with connect(url) as conn:
        assert conn.execute("SELECT state FROM alert_streams WHERE stream_id=%s", (imported["stream_id"],)).fetchone()["state"] is None


def test_nulls_real_zeros_gaps_and_warmup_are_preserved(seeded, package):
    url, repo, _ = seeded
    with connect(url) as conn:
        rows = conn.execute("SELECT record,observation_scope FROM telemetry WHERE source_id=%s", (DATASET_ID,)).fetchall()
    actual = {(r["record"]["serial_number"], r["record"]["date"]): r for r in rows}
    assert len(actual) == 8040
    for name, scope in [(APPLICATION_FILES[6], "visible"), (APPLICATION_FILES[2], "warmup")]:
        for expected in package.tables[name]:
            row = actual[(expected["serial_number"], expected["date"].isoformat())]
            assert row["observation_scope"] == scope
            for key, value in expected.items():
                assert row["record"][key] == (value.isoformat() if type(value) is date else value)
                if key.startswith("smart_") or key == "capacity_bytes":
                    assert type(row["record"][key]) is type(value)
    assert 266 * 30 - sum(r["observation_scope"] == "visible" for r in rows) == 201
    serial = package.tables[APPLICATION_FILES[2]][0]["serial_number"]
    visible = repo.telemetry(drive_id(serial), source_id=DATASET_ID, through_date="2026-05-15", days=90)
    warm = repo.telemetry(drive_id(serial), source_id=DATASET_ID, through_date="2026-05-15", days=31, include_warmup=True)
    assert all(r["record"]["date"] >= "2026-04-16" for r in visible)
    assert any(r["record"]["date"] == "2026-04-15" for r in warm)


async def test_mcp_multiple_drive_exact_context_reads_without_inference(seeded, package, monkeypatch):
    url, _, imported = seeded
    def unexpected(*args, **kwargs):
        raise AssertionError("Stored tool read triggered inference or SHAP")
    monkeypatch.setattr(SnapshotScorer, "__init__", unexpected)
    backend = PostgresBackend(url, source_id=DATASET_ID, demo_date="2026-05-15", stream_id=imported["stream_id"])
    with pytest.raises(ValueError, match="fixed historical today"):
        PostgresBackend(url, source_id=DATASET_ID, demo_date="2026-05-16", stream_id=imported["stream_id"])
    selected = package.tables[APPLICATION_FILES[5]][:2]
    async with Client(build_server(backend)) as client:
        for p in selected:
            context = {"drive_id": drive_id(p["serial_number"]), "date": "2026-05-15", "snapshot_id": p["snapshot_id"]}
            response = await client.call_tool("get_prediction", context)
            assert not response.is_error
            result = response.structured_content or json.loads(response.content[0].text)
            assert result["prediction_id"] == p["prediction_id"] and result["uncalibrated_score"] == p["uncalibrated_score"]
            evidence = await client.call_tool("get_drive_evidence", context)
            result = evidence.structured_content or json.loads(evidence.content[0].text)
            assert result["found"] and result["drive_metadata"]["serial_number"] == p["serial_number"]
            assert result["observable_notes"]["description_is_physical_failure_diagnosis"] is False
            history = await client.call_tool("get_smart_history", {**context, "attributes": [191, 197], "days": 90})
            result = history.structured_content or json.loads(history.content[0].text)
            assert result["snapshot_id"] == p["snapshot_id"] and result["warmup_excluded"]
            assert all(point["date"] >= "2026-04-16" for series in result["series"] for point in series["points"])
            explanation = await client.call_tool("explain_prediction", context)
            result = explanation.structured_content or json.loads(explanation.content[0].text)
            assert not result["found"] and result["snapshot_id"] == p["snapshot_id"] and result["snapshot_sha256"]
        mismatch = await client.call_tool("get_prediction", {"drive_id": drive_id(selected[0]["serial_number"]), "snapshot_id": selected[1]["snapshot_id"]})
        assert not mismatch.structured_content["found"]
        future = await client.call_tool("get_prediction", {"drive_id": drive_id(selected[0]["serial_number"]), "date": "2026-05-16"})
        assert future.is_error
    assert not backend.failure_prediction(drive_id(selected[0]["serial_number"]), "2026-05-14").found


def test_evaluation_payload_and_manifest_curation_never_become_evidence(dataset, package, seeded, tmp_path):
    sentinel = "PRIVATE_FUTURE_OUTCOME_SENTINEL"
    manifest = json.loads((dataset / "manifest.json").read_text())
    manifest["date_selection_rule"] = sentinel
    changed = rewrite_dataset(dataset, tmp_path / "private-evaluation.directory", {
        "manifest.json": json.dumps(manifest).encode(), "evaluation_only/case_definitions.json": json.dumps({"failure_within_7d": sentinel}).encode()})
    with pytest.raises(ValueError, match="curation/evaluation"):
        load_demo(changed)
    url, repo, _ = seeded
    with pytest.raises(ValueError):
        repo.import_demo(changed)
    with connect(url) as conn:
        for table, column in [("sources", "provenance"), ("predictions", "record"), ("feature_snapshots", "record"),
                              ("alert_decisions", "record"), ("telemetry", "record"), ("observable_notes", "record"), ("dataset_drive_metadata", "record")]:
            values = conn.execute(sql.SQL("SELECT {} FROM {}").format(sql.Identifier(column), sql.Identifier(table))).fetchall()
            serialized = json.dumps(values)
            assert sentinel not in serialized and "failure_within_7d" not in serialized and "case_curation_label" not in serialized
    for provenance in [{"failure_within_7d": 1}, {"nested": {"case_curation_label": "private"}}, {"path": "evaluation_only/outcomes.parquet"}]:
        with pytest.raises(ValueError, match="Evaluation"):
            repo.import_snapshots(package.snapshot_records(), source_id="forbidden", source_kind="historical_demo", provenance=provenance)


def test_extra_outcome_columns_files_and_bad_hashes_are_rejected(dataset, tmp_path):
    table = pq.read_table(dataset / APPLICATION_FILES[3])
    poisoned = table.append_column("recorded_failure_date", pa.array([None] * len(table), type=pa.date32()))
    changed = rewrite_dataset(dataset, tmp_path / "outcome-column.directory", {APPLICATION_FILES[3]: parquet_bytes(poisoned)})
    with pytest.raises(ValueError, match="columns"):
        load_demo(changed)
    extra = rewrite_dataset(dataset, tmp_path / "outcome-file.directory", {"application/outcomes.parquet": b"forbidden"})
    with pytest.raises(ValueError, match="allowlist"):
        load_demo(extra)
    corrupt = tmp_path / "corrupt"
    shutil.copytree(dataset, corrupt)
    target = corrupt / APPLICATION_FILES[6]
    target.write_bytes(target.read_bytes() + b"corruption")
    with pytest.raises(ValueError, match="checksum mismatch"):
        load_demo(corrupt)


def test_bad_saved_score_rolls_back_after_telemetry_inserts(dataset, tmp_path):
    table = pq.read_table(dataset / APPLICATION_FILES[5])
    values = table.column("uncalibrated_score").to_pylist()
    values[0] = 1.0
    table = table.set_column(table.schema.get_field_index("uncalibrated_score"), table.schema.field("uncalibrated_score"), pa.array(values, type=pa.float64()))
    changed = rewrite_dataset(dataset, tmp_path / "conflicting-score.directory", {APPLICATION_FILES[5]: parquet_bytes(table)})
    url, schema, isolated = schema_url()
    try:
        migrate(isolated)
        with pytest.raises(ValueError, match="differs from frozen"):
            PredictionRepository(isolated).import_demo(changed)
        with connect(isolated) as conn:
            for table in ["sources", "datasets", "telemetry", "feature_snapshots", "predictions", "alert_decisions", "observable_notes"]:
                assert conn.execute(sql.SQL("SELECT count(*) AS n FROM {}").format(sql.Identifier(table))).fetchone()["n"] == 0
    finally:
        drop_schema(url, schema)


def test_additive_migration_preserves_previous_evidence_and_statuses(package):
    url, schema, isolated = schema_url()
    try:
        migration_root = Path(__import__("drivepulse.storage.database", fromlist=["migrate"]).__file__).parent / "migrations"
        first = (migration_root / "001_prediction_evidence.sql").read_bytes()
        with connect(isolated) as conn:
            conn.execute("CREATE TABLE schema_migrations (name text PRIMARY KEY, sha256 text NOT NULL)")
            conn.execute(first.decode())
            conn.execute("INSERT INTO schema_migrations VALUES (%s,%s)", ("001_prediction_evidence.sql", hashlib.sha256(first).hexdigest()))
            conn.execute("INSERT INTO sources VALUES ('old-fixture','fixture','{}')")
            conn.execute("INSERT INTO drives VALUES ('old-drive','old-serial','TOSHIBA MG07ACA14TA')")
            conn.execute("INSERT INTO telemetry VALUES ('old-telemetry','old-fixture','old-drive','2026-03-01','{\"smart_5_raw\":0}')")
            conn.execute("INSERT INTO feature_snapshots VALUES ('old-snapshot','old-drive','2026-03-01','old-pipeline','old-hash','{}')")
            conn.execute("INSERT INTO source_snapshots VALUES ('old-fixture','old-snapshot')")
            conn.execute("INSERT INTO predictions VALUES ('old-prediction','old-snapshot','old-model','old-contract',0.25,'{\"uncalibrated_score\":0.25}')")
            conn.execute("INSERT INTO alert_streams VALUES ('old-stream','old-fixture','{}',NULL)")
            conn.execute("INSERT INTO alert_decisions VALUES ('old-decision','old-prediction','old-stream','{\"emitted_research_alert\":false}')")
        migrate(isolated)
        migrate(isolated)
        with connect(isolated) as conn:
            old = conn.execute("SELECT record,observation_scope FROM telemetry WHERE telemetry_id='old-telemetry'").fetchone()
            assert old == {"record": {"smart_5_raw": 0}, "observation_scope": "visible"}
            assert conn.execute("SELECT record FROM predictions WHERE prediction_id='old-prediction'").fetchone()["record"] == {"uncalibrated_score": 0.25}
            assert conn.execute("SELECT record FROM alert_decisions WHERE decision_id='old-decision'").fetchone()["record"] == {"emitted_research_alert": False}
            assert conn.execute("SELECT snapshot_id FROM source_snapshots WHERE source_id='old-fixture'").fetchone()["snapshot_id"] == "old-snapshot"
            assert conn.execute("SELECT state FROM alert_streams WHERE stream_id='old-stream'").fetchone()["state"] is None
            applied = conn.execute("SELECT name,sha256 FROM schema_migrations ORDER BY name").fetchall()
            expected = sorted(migration_root.glob("*.sql"))
            assert [p.name for p in expected] == ["001_prediction_evidence.sql", "002_fixed_date_datasets.sql", "003_stored_explanations.sql", "004_chat.sql", "005_knowledge_index.sql", "006_lexical_knowledge.sql", "007_uploaded_reports.sql", "008_chat_titles.sql"]
            assert applied == [{"name": p.name, "sha256": hashlib.sha256(p.read_bytes()).hexdigest()} for p in expected]
    finally:
        drop_schema(url, schema)


@pytest.mark.parametrize("reference", ["contracts/feature_schema.json", "contracts/raw_telemetry.json", "models/identity.json", "models/lightgbm_toshiba_cutoff_correct_v1.txt", "policy/research_operational_0p5.json"])
def test_each_shared_artifact_reference_is_verified(dataset, tmp_path, reference):
    manifest = json.loads((dataset / "manifest.json").read_text())
    manifest["artifact_references"][reference]["sha256"] = "0" * 64
    changed = rewrite_dataset(dataset, tmp_path / "bad-reference", {"manifest.json": json.dumps(manifest).encode()})
    with pytest.raises(ValueError, match="checksum mismatch"):
        load_demo(changed)


def test_unpacked_integrity_and_historical_provenance_are_distinct(dataset, package):
    manifest_bytes = (dataset / "manifest.json").read_bytes()
    manifest = json.loads(manifest_bytes)
    assert package.archive_sha256 == manifest["historical_archive_sha256"]
    assert package.manifest_sha256 == manifest["historical_manifest_sha256"]
    assert package.source_provenance["dataset_manifest_sha256"] == hashlib.sha256(manifest_bytes).hexdigest()
    assert package.source_provenance["dataset_format"] == "drivepulse-unpacked-dataset-v1"
    assert package.manifest_sha256 != package.source_provenance["dataset_manifest_sha256"]
    assert package.verified_files == 7


def test_conflicting_valid_directory_reimport_preserves_all_records(dataset, seeded, tmp_path):
    url, repo, _ = seeded
    table = pq.read_table(dataset / APPLICATION_FILES[0])
    values = table.column("capacity_bytes").to_pylist()
    values[0] += 1
    table = table.set_column(table.schema.get_field_index("capacity_bytes"), table.schema.field("capacity_bytes"), pa.array(values, type=pa.int64()))
    changed = rewrite_dataset(dataset, tmp_path / "conflicting-directory", {APPLICATION_FILES[0]: parquet_bytes(table)})
    load_demo(changed)  # Valid types/references/checksums; immutable identity conflict.
    tables = ["sources", "datasets", "drives", "telemetry", "feature_snapshots", "source_snapshots", "predictions", "alert_streams", "alert_decisions", "dataset_drive_metadata", "observable_notes"]
    def contents():
        with connect(url) as conn:
            return {name: sorted(json.dumps(row, sort_keys=True, default=str) for row in conn.execute(sql.SQL("SELECT * FROM {}").format(sql.Identifier(name))).fetchall()) for name in tables}
    before = contents()
    with pytest.raises(ImportConflict):
        repo.import_demo(changed)
    assert contents() == before
