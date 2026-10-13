"""Fixed-date demo checks against the archive and real isolated PostgreSQL schemas."""
import copy
from datetime import date
import hashlib
import json
import os
from pathlib import Path
import uuid
import zipfile

import pytest
pytest.importorskip("pyarrow", reason="Install the demo extra for Parquet integration checks")
import pyarrow as pa
import pyarrow.parquet as pq
import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo
from mcp import Client

from drivepulse.prediction.demo import APPLICATION_FILES, DATASET_ID, load_demo, verify_demo
from drivepulse.prediction.model import SnapshotScorer, drive_id
from drivepulse.storage.database import connect, migrate
from drivepulse.storage.repository import ImportConflict, PredictionRepository
from drivepulse.mcp.postgres import PostgresBackend
from drivepulse.mcp.server import build_server


@pytest.fixture(scope="module")
def archive():
    path = Path(os.environ.get("DRIVEPULSE_DEMO_PACKAGE", Path(__file__).resolve().parents[2] / "DrivePulse_demo_2026-05-15_v2.zip"))
    if not path.is_file():
        pytest.skip("Provide DRIVEPULSE_DEMO_PACKAGE or the repository-root demo ZIP")
    return path


@pytest.fixture(scope="module")
def package(archive):
    return load_demo(archive)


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
def seeded(archive, scorer):
    url, schema, isolated = schema_url()
    try:
        migrate(isolated)
        migrate(isolated)
        repo = PredictionRepository(isolated)
        imported = repo.import_demo(archive, scorer=scorer)
        yield isolated, repo, imported
    finally:
        drop_schema(url, schema)


def rewrite_archive(path, destination, changes):
    with zipfile.ZipFile(path) as original:
        entries = {n: original.read(n) for n in original.namelist()}
    entries.update(changes)
    manifest = json.loads(entries["manifest.json"])
    for name, body in changes.items():
        if name != "manifest.json":
            manifest["files"][name] = {"sha256": hashlib.sha256(body).hexdigest(), "bytes": len(body),
                                        "access": "evaluation_only" if name.startswith("evaluation_only/") else "application_or_technical_provenance"}
    entries["manifest.json"] = json.dumps(manifest).encode()
    with zipfile.ZipFile(destination, "w", zipfile.ZIP_DEFLATED) as target:
        for name, body in entries.items():
            target.writestr(name, body)
    return destination


def parquet_bytes(table):
    buffer = pa.BufferOutputStream()
    pq.write_table(table, buffer)
    return buffer.getvalue().to_pybytes()


def test_archive_verifies_all_features_scores_and_types(package, scorer):
    result = verify_demo(package, scorer)
    assert result["manifest_files"] == 22 and result["source_feature_comparisons"] == 266
    assert result["score_max_abs_error"] <= 1e-12
    for r in package.tables[APPLICATION_FILES[1]]:
        assert type(r["prediction_date"]) is date
        assert type(r["history_days_available"]) is int
    assert any(r["days_since_last_increase_30d__smart_5_reallocated_sectors_raw"] is None for r in package.tables[APPLICATION_FILES[1]])


def test_initial_counts_and_identical_repeat_do_not_score_or_replay(seeded, archive, scorer, monkeypatch):
    _, repo, imported = seeded
    assert imported["snapshots"] == imported["predictions"] == imported["alert_decisions"] == 266
    assert imported["visible_telemetry"] == 7779 and imported["warmup_telemetry"] == 261
    assert imported["drive_metadata"] == imported["observable_notes"] == 266
    def unexpected(*args, **kwargs):
        raise AssertionError("Repeat import or saved status reconstruction triggered inference/replay")
    monkeypatch.setattr(scorer, "score", unexpected)
    monkeypatch.setattr(scorer, "decisions", unexpected)
    repeated = repo.import_demo(archive, scorer=scorer)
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


def test_evaluation_payload_and_manifest_curation_never_become_evidence(archive, package, seeded, tmp_path):
    sentinel = "PRIVATE_FUTURE_OUTCOME_SENTINEL"
    with zipfile.ZipFile(archive) as z:
        manifest = json.loads(z.read("manifest.json"))
    manifest["date_selection_rule"] = sentinel
    changed = rewrite_archive(archive, tmp_path / "private-evaluation.zip", {
        "manifest.json": json.dumps(manifest).encode(), "evaluation_only/case_definitions.json": json.dumps({"failure_within_7d": sentinel}).encode()})
    isolated = load_demo(changed)
    assert sentinel not in json.dumps(isolated.source_provenance)
    assert set(isolated.tables) == set(APPLICATION_FILES)
    url, repo, _ = seeded
    with pytest.raises(ImportConflict):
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


def test_extra_outcome_columns_files_and_bad_hashes_are_rejected(archive, tmp_path):
    with zipfile.ZipFile(archive) as z:
        table = pq.read_table(pa.BufferReader(z.read(APPLICATION_FILES[3])))
    poisoned = table.append_column("recorded_failure_date", pa.array([None] * len(table), type=pa.date32()))
    changed = rewrite_archive(archive, tmp_path / "outcome-column.zip", {APPLICATION_FILES[3]: parquet_bytes(poisoned)})
    with pytest.raises(ValueError, match="columns"):
        load_demo(changed)
    extra = rewrite_archive(archive, tmp_path / "outcome-file.zip", {"application/outcomes.parquet": b"forbidden"})
    with pytest.raises(ValueError, match="allowlist"):
        load_demo(extra)
    with zipfile.ZipFile(archive) as z, zipfile.ZipFile(tmp_path / "corrupt.zip", "w") as out:
        for n in z.namelist():
            out.writestr(n, z.read(n) + (b"corruption" if n == APPLICATION_FILES[6] else b""))
    with pytest.raises(ValueError, match="checksum mismatch"):
        load_demo(tmp_path / "corrupt.zip")


def test_bad_saved_score_rolls_back_after_telemetry_inserts(archive, tmp_path):
    with zipfile.ZipFile(archive) as z:
        table = pq.read_table(pa.BufferReader(z.read(APPLICATION_FILES[5])))
    values = table.column("uncalibrated_score").to_pylist()
    values[0] = 1.0
    table = table.set_column(table.schema.get_field_index("uncalibrated_score"), table.schema.field("uncalibrated_score"), pa.array(values, type=pa.float64()))
    changed = rewrite_archive(archive, tmp_path / "conflicting-score.zip", {APPLICATION_FILES[5]: parquet_bytes(table)})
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
        migrate(isolated)
        migrate(isolated)
        with connect(isolated) as conn:
            old = conn.execute("SELECT record,observation_scope FROM telemetry WHERE telemetry_id='old-telemetry'").fetchone()
            assert old == {"record": {"smart_5_raw": 0}, "observation_scope": "visible"}
            assert conn.execute("SELECT count(*) AS n FROM schema_migrations").fetchone()["n"] == 2
    finally:
        drop_schema(url, schema)
