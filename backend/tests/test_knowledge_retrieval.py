"""Real CPU embeddings, reviewed sources, and the integrated MCP contract."""
import copy
import hashlib
import json
import os
from pathlib import Path
import shutil
import sqlite3

import pytest
from mcp import Client

from drivepulse.knowledge.backend import RetrievalBackend
from drivepulse.knowledge.corpus import HARDWARE, reviewed_corpus
from drivepulse.knowledge.embedding import Embedder, setup_model
from drivepulse.knowledge.index import KnowledgeIndex, ingest, read_connection
from drivepulse.knowledge.verification import evaluate
from drivepulse.mcp.backends import SampleBackend
from drivepulse.mcp.server import build_server

CORPUS = Path(__file__).resolve().parents[2] / "knowledge"


@pytest.fixture(scope="module")
def embedder():
    # Explicit setup is required; never auto-download while running tests or serving MCP.
    model = Path(os.environ.get("DRIVEPULSE_TEST_EMBEDDING_DIR", CORPUS / "processed" / "model"))
    worker = Embedder(model)
    yield worker
    worker.close()


@pytest.fixture(scope="module")
def prepared(tmp_path_factory, embedder):
    path = tmp_path_factory.mktemp("knowledge") / "index.sqlite3"
    counts = ingest(CORPUS, path, embedder)
    return path, KnowledgeIndex(path, embedder), counts


def rows(path):
    with read_connection(path) as conn:
        return conn.execute("SELECT * FROM chunks ORDER BY chunk_id").fetchall()


def changed_corpus(tmp_path, mutate):
    root = tmp_path / "reviewed"
    root.mkdir()
    shutil.copy2(CORPUS / "sources.json", root / "sources.json")
    shutil.copytree(CORPUS / "documents", root / "documents")
    sources = json.loads((root / "sources.json").read_text(encoding="utf-8"))
    mutate(root, sources)
    (root / "sources.json").write_text(json.dumps(sources), encoding="utf-8")
    return root


def test_repeat_is_noop_without_reembedding(prepared, embedder, monkeypatch):
    path, _, counts = prepared
    assert counts == {"sources": 7, "chunks": 41, "inserted": 41, "unchanged": 0}
    before = rows(path)
    monkeypatch.setattr(embedder, "encode", lambda *args: pytest.fail("identical re-ingestion recomputed embeddings"))
    assert ingest(CORPUS, path, embedder)["unchanged"] == 41
    assert rows(path) == before


def test_conflicting_ingestion_rolls_back(prepared, embedder, tmp_path):
    path, _, _ = prepared
    def mutate(root, sources):
        sources[-1]["version"] += "-changed"
    changed = changed_corpus(tmp_path, mutate)
    before = rows(path)
    with pytest.raises(ValueError, match="Conflicting immutable"):
        ingest(changed, path, embedder)
    assert rows(path) == before


def test_reviewed_hashes_references_and_hardware(prepared):
    _, index, _ = prepared
    sources, chunks, _ = reviewed_corpus(CORPUS)
    assert len(sources) == 7 and len(chunks) == 41
    for chunk in chunks:
        resolved = index.resolve(chunk["chunk_id"])
        assert resolved == chunk
        assert resolved["source"]["url"] or resolved["source"]["local_reference"]
        assert resolved["section"]
        assert set(resolved["source"]["hardware"]) <= set(HARDWARE)
    with pytest.raises(ValueError, match="Unknown citation"):
        index.resolve("invented-citation-id")


def test_manufacturer_source_cannot_be_relabelled_as_other_hardware(tmp_path):
    def mutate(root, sources):
        sources[0]["hardware"] = [HARDWARE[1]]
    with pytest.raises(ValueError, match="hardware applicability"):
        reviewed_corpus(changed_corpus(tmp_path, mutate))


def test_all_authored_expected_passages_and_unsupported_cases(prepared):
    result = evaluate(prepared[1], CORPUS / "evaluation-questions.json")
    assert result["cases"] == 25 and result["passed"] == 25, result


@pytest.mark.parametrize("top_k", [0, 11, True, 1.5])
def test_limits_enforced_inside_index(prepared, top_k):
    with pytest.raises(ValueError, match="top_k"):
        prepared[1].search("SMART units", top_k)


@pytest.mark.parametrize("query", ["", " ", "a" * 513])
def test_query_limits(prepared, query):
    with pytest.raises(ValueError, match="query"):
        prepared[1].search(query)


def test_hardware_filter_limits_and_identifier_matching(prepared):
    index = prepared[1]
    response = index.search("Operating ambient temperature", 1, HARDWARE[0])
    assert len(response.results) == 1
    assert response.results[0].source_id == "toshiba-mg07-manual-r02"
    assert HARDWARE[1] not in response.results[0].hardware
    assert index.search("MG08ACA16TA capacity", 3, HARDWARE[0]).no_relevant_results
    assert index.search("What are Samsung NVMe SMART values?", 3).no_relevant_results
    exact = index.search("smart_199_udma_crc_errors_raw units", 1)
    assert exact.results[0].chunk_id == "drivepulse-feature-dictionary-v1:smart-199"


def test_mean_pooling_dimensions_finite_norms_and_no_silent_truncation(embedder):
    import numpy as np
    vectors = embedder.encode(["SMART raw units", "SMART raw units"])
    assert vectors.shape == (2, 384)
    assert np.isfinite(vectors).all()
    np.testing.assert_allclose(np.linalg.norm(vectors, axis=1), 1, atol=1e-6)
    np.testing.assert_array_equal(vectors[0], vectors[1])
    with pytest.raises(ValueError, match="256 tokens"):
        embedder.encode(["temperature " * 300])


def test_cpu_worker_coexists_with_native_prediction_library(embedder):
    import lightgbm
    assert lightgbm.__version__ == "4.6.0"
    assert embedder.process.pid != os.getpid()
    assert embedder.encode(["SMART raw values are vendor-specific"]).shape == (1, 384)


def test_embedding_manifest_matches_runtime_metadata(embedder):
    from drivepulse.knowledge.embedding import FILES
    manifest = json.loads((CORPUS / "embedding-model.json").read_text())
    for key in ("model_id", "revision", "dimensions"):
        assert manifest[key] == embedder.metadata[key]
    for name, sha in FILES.items():
        assert manifest[name]["sha256"] == sha


@pytest.mark.parametrize("poison", ["failure_within_7d", "case_curation_label", "evaluation_only/outcomes.parquet", "ANTHROPIC_API_KEY"])
def test_evaluation_and_credentials_cannot_enter_reviewed_corpus(tmp_path, poison):
    def mutate(root, sources):
        path = root / sources[0]["document"]
        values = json.loads(path.read_text(encoding="utf-8"))
        values[0]["text"] = poison
        path.write_text(json.dumps(values), encoding="utf-8")
        sources[0]["document_sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
    with pytest.raises(ValueError, match="forbidden"):
        reviewed_corpus(changed_corpus(tmp_path, mutate))


def test_no_repository_crawl_and_only_allowlisted_metadata(tmp_path):
    def mutate(root, sources):
        (root / "evaluation_only").mkdir()
        (root / "evaluation_only/outcomes.json").write_text("NOT_APPLICATION_DATA")
        (root / "secret.env").write_text("DO_NOT_READ")
    root = changed_corpus(tmp_path, mutate)
    sources, chunks, _ = reviewed_corpus(root)
    assert "DO_NOT_READ" not in json.dumps(chunks)
    sources[0]["document"] = "evaluation_only/outcomes.json"
    (root / "sources.json").write_text(json.dumps(sources))
    with pytest.raises(ValueError, match="allowlisted"):
        reviewed_corpus(root)


def test_corrupt_passage_or_embedding_is_rejected(prepared, embedder, tmp_path):
    path = tmp_path / "corrupt.sqlite3"
    shutil.copy2(prepared[0], path)
    with sqlite3.connect(path) as conn:
        conn.execute("UPDATE chunks SET embedding=zeroblob(length(embedding)) WHERE chunk_id=(SELECT min(chunk_id) FROM chunks)")
    with pytest.raises(ValueError, match="Invalid stored embedding"):
        KnowledgeIndex(path, embedder).search("SMART raw units")
    with pytest.raises(ValueError, match="Conflicting persisted chunks"):
        ingest(CORPUS, path, embedder)


def test_queries_do_not_download_or_load_prediction_model(prepared, monkeypatch):
    import urllib.request
    from drivepulse.prediction.model import SnapshotScorer
    monkeypatch.setattr(urllib.request, "urlopen", lambda *a, **k: pytest.fail("network access on retrieval"))
    monkeypatch.setattr(SnapshotScorer, "__init__", lambda *a, **k: pytest.fail("prediction/SHAP model loaded"))
    assert prepared[1].search("SHAP raw log odds", 1).results


async def test_mcp_against_populated_index_preserves_structured_results(prepared):
    sample = SampleBackend()
    wrapped = RetrievalBackend(sample, prepared[1])
    assert wrapped.failure_prediction("SAMPLE-FAILING-1", None) == sample.failure_prediction("SAMPLE-FAILING-1", None)
    assert wrapped.explain_prediction("SAMPLE-FAILING-1", None, 3) == sample.explain_prediction("SAMPLE-FAILING-1", None, 3)
    assert wrapped.smart_history("SAMPLE-FAILING-1", [5], 30) == sample.smart_history("SAMPLE-FAILING-1", [5], 30)
    async with Client(build_server(wrapped)) as client:
        result = await client.call_tool("search_knowledge", {"query": "What sector format does MG07ACA14TA use?", "top_k": 1, "drive_model": HARDWARE[0]})
        assert not result.is_error
        payload = result.structured_content
        assert payload["results"][0]["chunk_id"] == "toshiba-mg07-manual-r02:model-table"
        assert payload["results"][0]["page"] == 3
        assert payload["results"][0]["url"].startswith("https://")
        empty = await client.call_tool("search_knowledge", {"query": "Spindle screw torque in Nm?"})
        assert empty.structured_content["no_relevant_results"] and empty.structured_content["reason"]
        invalid = await client.call_tool("search_knowledge", {"query": "SMART units", "top_k": 11})
        assert invalid.is_error


async def test_document_retrieval_with_isolated_postgres_backend(prepared):
    import uuid
    import psycopg
    from psycopg import sql
    from psycopg.conninfo import make_conninfo
    from drivepulse.storage.database import migrate, connect
    from drivepulse.mcp.postgres import PostgresBackend
    url = os.environ.get("DRIVEPULSE_TEST_DATABASE_URL")
    if not url:
        pytest.skip("Set DRIVEPULSE_TEST_DATABASE_URL for isolated PostgreSQL integration")
    schema = "knowledge_" + uuid.uuid4().hex
    with psycopg.connect(url, autocommit=True) as conn:
        conn.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
    isolated = make_conninfo(url, options=f"-c search_path={schema}")
    try:
        migrate(isolated)
        with connect(isolated) as conn:
            conn.execute("INSERT INTO sources VALUES ('knowledge-regression','fixture','{}')")
            conn.execute("INSERT INTO alert_streams VALUES ('knowledge-stream','knowledge-regression','{}',NULL)")
        evidence = PostgresBackend(isolated, source_id="knowledge-regression", demo_date="2026-05-15", stream_id="knowledge-stream")
        wrapped = RetrievalBackend(evidence, prepared[1])
        assert wrapped.failure_prediction("missing", None) == evidence.failure_prediction("missing", None)
        assert wrapped.explain_prediction("missing", None, 3) == evidence.explain_prediction("missing", None, 3)
        async with Client(build_server(wrapped)) as client:
            result = await client.call_tool("search_knowledge", {"query": "SMART 3 milliseconds", "top_k": 1})
            assert not result.is_error
            assert result.structured_content["results"][0]["chunk_id"] == "drivepulse-feature-dictionary-v1:smart-3"
        with connect(isolated) as conn:
            assert conn.execute("SELECT count(*) AS n FROM predictions").fetchone()["n"] == 0
            assert conn.execute("SELECT count(*) AS n FROM prediction_explanations").fetchone()["n"] == 0
    finally:
        with psycopg.connect(url, autocommit=True) as conn:
            conn.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))


def test_explicit_setup_repeat_and_corruption_check(embedder, monkeypatch, tmp_path):
    import urllib.request
    from drivepulse.knowledge.embedding import FILES
    model_dir = Path(os.environ.get("DRIVEPULSE_TEST_EMBEDDING_DIR", CORPUS / "processed/model"))
    monkeypatch.setattr(urllib.request, "urlopen", lambda *a, **k: pytest.fail("identical model setup downloaded again"))
    setup_model(model_dir)
    for name in FILES:
        # A corrupt tokenizer is enough to verify pre-existing artifacts cannot be overwritten.
        if name == "tokenizer.json":
            (tmp_path / name).write_bytes(b"corrupt")
    # Model comes first; make its valid artifact a hard link to avoid copying 90 MB.
    os.link(model_dir / "model.onnx", tmp_path / "model.onnx")
    with pytest.raises(ValueError, match="conflict"):
        setup_model(tmp_path)
