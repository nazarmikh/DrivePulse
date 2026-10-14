"""Native SHAP checks using stored demo records only; never read archives/outcomes."""
import copy
import json
import math
import os
from pathlib import Path
import uuid

import lightgbm
import psycopg
from psycopg import sql
from psycopg.conninfo import make_conninfo
from psycopg.types.json import Jsonb
import pytest
from mcp import Client
from scipy.special import expit

from drivepulse.prediction.explanations import DEMO_SOURCE, DEMO_DATE, METHOD, calculate, prepare, stored_rows
from drivepulse.prediction.model import SnapshotScorer, digest
from drivepulse.storage.database import connect, migrate
from drivepulse.storage.repository import ImportConflict, PredictionRepository
from drivepulse.mcp.postgres import PostgresBackend
from drivepulse.mcp.server import build_server


class PrivateConnection(str):
    def __repr__(self):
        return "<local PostgreSQL test connection; credentials hidden>"


@pytest.fixture(scope="module")
def stored_database():
    url = os.environ.get("DRIVEPULSE_TEST_DATABASE_URL")
    if not url:
        pytest.skip("Set DRIVEPULSE_TEST_DATABASE_URL to a local PostgreSQL test database")
    schema = "shap_seed_" + uuid.uuid4().hex
    with psycopg.connect(url, autocommit=True) as conn:
        conn.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
    isolated = PrivateConnection(make_conninfo(url, options=f"-c search_path={schema}"))
    try:
        migrate(isolated)
        from drivepulse.prediction.demo import DATASET_ROOT
        PredictionRepository(isolated).import_demo(DATASET_ROOT)
        yield isolated
    finally:
        cleanup(url, schema)



def clone_stored_dataset(url):
    schema = "shap_" + uuid.uuid4().hex
    with psycopg.connect(url, autocommit=True) as conn:
        conn.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
    isolated = PrivateConnection(make_conninfo(url, options=f"-c search_path={schema}"))
    migrate(isolated)
    tables = ["sources", "artifact_versions", "drives", "feature_snapshots", "source_snapshots", "predictions",
              "datasets", "alert_streams", "alert_decisions"]
    with connect(url) as source:
        source_schema = source.execute("SELECT current_schema() AS name").fetchone()["name"]
    with connect(isolated) as conn:
        for table in tables:
            conn.execute(sql.SQL("INSERT INTO {} SELECT * FROM {}.{}").format(sql.Identifier(table), sql.Identifier(source_schema), sql.Identifier(table)))
    return schema, isolated


def cleanup(url, schema):
    with psycopg.connect(url, autocommit=True) as conn:
        conn.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))


@pytest.fixture(scope="module")
def prepared(stored_database):
    schema, isolated = clone_stored_dataset(stored_database)
    try:
        result = prepare(isolated)
        with connect(isolated) as conn:
            rows = stored_rows(conn)
            records = conn.execute("SELECT record FROM prediction_explanations ORDER BY prediction_id").fetchall()
            stream = conn.execute("SELECT stream_id FROM alert_streams WHERE source_id=%s", (DEMO_SOURCE,)).fetchone()["stream_id"]
        yield isolated, result, rows, [r["record"] for r in records], stream
    finally:
        cleanup(stored_database, schema)


def test_all_266_reconstruct_margins_scores_values_and_references(prepared):
    url, result, rows, records, _ = prepared
    assert result["inserted"] == result["verified_explanations"] == len(records) == 266
    scorer = SnapshotScorer(inference_only=True)
    for row, record in zip(rows, records):
        assert record["prediction_id"] == row["prediction_id"] and record["snapshot_id"] == row["snapshot_id"]
        assert record["model_sha256"] == row["model_sha256"] and record["pipeline_version"] == row["pipeline_version"]
        assert record["snapshot_sha256"] == digest(row["snapshot"]["features"])
        terms = record["features"]
        assert len(terms) == 79 and [t["feature"] for t in terms] == scorer.runtime.features
        assert record["categorical_encoding"] == {"model": scorer.runtime.models}
        total = record["baseline"] + math.fsum(t["shap_value"] for t in terms)
        assert abs(total - record["raw_margin"]) <= 1e-8
        assert abs(float(expit(total)) - row["uncalibrated_score"]) <= 1e-12
        for term in terms:
            value = row["snapshot"]["features"][term["feature"]]
            assert term["feature_value"] == value and type(term["feature_value"]) is type(value)
    with connect(url) as conn:
        assert conn.execute("SELECT count(*) AS n FROM explanation_references").fetchone()["n"] == 266
        flags = conn.execute("SELECT record FROM alert_decisions").fetchall()
        assert sum(d["record"]["threshold_crossing"] for d in flags) == 246
        assert sum(not d["record"]["threshold_crossing"] for d in flags) == 20


def test_repeat_is_noop_and_preparation_never_reads_outcomes(prepared, monkeypatch):
    url = prepared[0]
    original_bytes, original_text = Path.read_bytes, Path.read_text
    def guard(path):
        text = str(path).replace("\\", "/").lower()
        if "evaluation_only" in text or "evaluation_outcomes" in text or "curation" in text:
            raise AssertionError("Outcome/curation file read attempted")
    def safe_bytes(path, *args, **kwargs):
        guard(path)
        return original_bytes(path, *args, **kwargs)
    def safe_text(path, *args, **kwargs):
        guard(path)
        return original_text(path, *args, **kwargs)
    monkeypatch.setattr(Path, "read_bytes", safe_bytes)
    monkeypatch.setattr(Path, "read_text", safe_text)
    import zipfile
    monkeypatch.setattr(zipfile, "ZipFile", lambda *args, **kwargs: pytest.fail("Archive read attempted"))
    result = prepare(url)
    assert result["inserted"] == 0 and result["unchanged"] == 266


def test_conflicting_explanation_rejects_and_rolls_back(stored_database, prepared):
    schema, isolated = clone_stored_dataset(stored_database)
    try:
        # The last key forces earlier inserts to occur before the conflict; all must roll back.
        record = copy.deepcopy(prepared[3][-1])
        record["features"][0]["shap_value"] += 0.001
        with connect(isolated) as conn:
            conn.execute("INSERT INTO prediction_explanations VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (record["explanation_id"], record["prediction_id"], record["snapshot_id"], record["snapshot_sha256"],
                 record["model_sha256"], record["pipeline_version"], METHOD, "raw_log_odds", digest(record), Jsonb(record)))
        with pytest.raises(ImportConflict, match="prediction_explanations"):
            prepare(isolated)
        with connect(isolated) as conn:
            assert conn.execute("SELECT count(*) AS n FROM prediction_explanations").fetchone()["n"] == 1
            assert conn.execute("SELECT count(*) AS n FROM explanation_references").fetchone()["n"] == 0
        row = prepared[2][-1]
        assert PredictionRepository(isolated).explanation(row["prediction"], row["snapshot"]) is None
    finally:
        cleanup(stored_database, schema)


def test_missing_known_prediction_is_explicit_and_does_not_compute(stored_database, prepared, monkeypatch):
    schema, isolated = clone_stored_dataset(stored_database)
    try:
        def forbidden(*args, **kwargs):
            raise AssertionError("Read triggered native computation")
        monkeypatch.setattr(SnapshotScorer, "__init__", forbidden)
        monkeypatch.setattr(lightgbm.Booster, "predict", forbidden)
        backend = PostgresBackend(isolated, source_id=DEMO_SOURCE, demo_date=DEMO_DATE, stream_id=prepared[4])
        row = prepared[2][0]
        response = backend.explain_prediction(row["drive_id"], DEMO_DATE, 5, row["snapshot_id"])
        assert not response.found and response.prediction_id == row["prediction_id"]
        assert response.snapshot_id == row["snapshot_id"] and "No matching stored" in response.reason
    finally:
        cleanup(stored_database, schema)


async def test_mcp_top_n_signs_exact_context_and_reads_without_model(prepared, monkeypatch):
    url, _, rows, records, stream = prepared
    def forbidden(*args, **kwargs):
        raise AssertionError("Stored retrieval triggered model/SHAP computation")
    monkeypatch.setattr(SnapshotScorer, "__init__", forbidden)
    monkeypatch.setattr(lightgbm.Booster, "predict", forbidden)
    backend = PostgresBackend(url, source_id=DEMO_SOURCE, demo_date=DEMO_DATE, stream_id=stream)
    async with Client(build_server(backend)) as client:
        for row, stored in zip(rows[:2], records[:2]):
            for n in [1, 5, 15]:
                response = await client.call_tool("explain_prediction", {"drive_id": row["drive_id"], "date": DEMO_DATE,
                    "snapshot_id": row["snapshot_id"], "top_n": n})
                assert not response.is_error
                payload = response.structured_content or json.loads(response.content[0].text)
                assert payload["found"] and payload["feature_count"] == 79 and payload["returned_feature_count"] == n
                assert payload["output_scale"] == "raw_log_odds" and payload["baseline"] == stored["baseline"]
                expected = sorted(stored["features"], key=lambda t: (-abs(t["shap_value"]), t["feature_index"]))[:n]
                assert [t["feature"] for t in payload["features"]] == [t["feature"] for t in expected]
                assert [t["shap_value"] for t in payload["features"]] == [t["shap_value"] for t in expected]
                for term in payload["features"]:
                    sign = term["shap_value"]
                    assert term["direction"] == ("increases_model_output" if sign > 0 else "decreases_model_output" if sign < 0 else "no_effect")
        mismatch = await client.call_tool("explain_prediction", {"drive_id": rows[0]["drive_id"], "snapshot_id": rows[1]["snapshot_id"]})
        assert not mismatch.structured_content["found"]
        invalid = await client.call_tool("explain_prediction", {"drive_id": rows[0]["drive_id"], "top_n": 80})
        assert invalid.is_error
    assert not backend.explain_prediction(rows[0]["drive_id"], "2026-05-14", 5).found


def test_wrong_model_snapshot_contract_and_pipeline_rejected_before_computation(prepared, monkeypatch):
    scorer = SnapshotScorer(inference_only=True)
    monkeypatch.setattr(lightgbm.Booster, "predict", lambda *args, **kwargs: pytest.fail("Invalid reference reached native prediction"))
    for field in ["model_sha256", "contract_sha256", "pipeline_version", "snapshot_id"]:
        rows = copy.deepcopy(prepared[2][:1])
        rows[0]["prediction"][field] = "mismatch"
        with pytest.raises(ValueError, match="match"):
            calculate(rows, scorer)
    rows = copy.deepcopy(prepared[2][:1])
    rows[0]["snapshot"]["features"]["smart_197_pending_sectors_raw"] = 999.0
    with pytest.raises(ValueError, match="checksum mismatch"):
        calculate(rows, scorer)


def test_foreign_references_and_immutable_payloads_are_enforced(prepared, stored_database):
    url, _, _, records, _ = prepared
    candidate = copy.deepcopy(records[0])
    candidate["explanation_id"] = "invalid-reference"
    candidate["snapshot_sha256"] = "wrong-snapshot-checksum"
    schema, isolated = clone_stored_dataset(stored_database)
    try:
        with connect(isolated) as conn:
            with pytest.raises(psycopg.errors.ForeignKeyViolation):
                conn.execute("INSERT INTO prediction_explanations VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                    (candidate["explanation_id"], candidate["prediction_id"], candidate["snapshot_id"], candidate["snapshot_sha256"],
                     candidate["model_sha256"], candidate["pipeline_version"], METHOD, "raw_log_odds", digest(candidate), Jsonb(candidate)))
    finally:
        cleanup(stored_database, schema)
    with connect(url) as conn:
        with pytest.raises(psycopg.errors.RaiseException, match="immutable"):
            conn.execute("UPDATE prediction_explanations SET record='{}'")


def test_wrong_date_and_incomplete_batch_are_not_silently_prepared(prepared):
    with connect(prepared[0]) as conn:
        with pytest.raises(ValueError, match="restricted"):
            stored_rows(conn, prediction_date="2026-05-14")


def test_incomplete_stored_batch_is_rejected(stored_database):
    schema, isolated = clone_stored_dataset(stored_database)
    try:
        with connect(isolated) as conn:
            conn.execute("TRUNCATE TABLE source_snapshots")
        with pytest.raises(ValueError, match="exactly 266"):
            prepare(isolated)
        with connect(isolated) as conn:
            assert conn.execute("SELECT count(*) AS n FROM prediction_explanations").fetchone()["n"] == 0
    finally:
        cleanup(stored_database, schema)
