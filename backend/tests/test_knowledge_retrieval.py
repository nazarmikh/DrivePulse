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


def test_unfamiliar_wording_routing_regressions(prepared):
    result = evaluate(prepared[1], CORPUS.parent / "evaluation/retrieval-routing.json")
    assert result["cases"] == 23 and result["passed"] == 23, result


@pytest.mark.parametrize(("query", "model", "source"), [
    ("TOSHIBA MG07ACA14TA drive specifications overview", None, "toshiba-mg07-manual-r02"),
    ("Provide details for mg07", None, "toshiba-mg07-manual-r02"),
    ("Tell me about the MG08 model", None, "toshiba-mg08-manual-r03"),
    ("Technical details", HARDWARE[1], "toshiba-mg08-manual-r03"),
    ("TOSHIBA MG07ACA14TA specifications overview capacity interface", HARDWARE[0], "toshiba-mg07-manual-r02"),
    ("MG08 specifications capacity sector format", None, "toshiba-mg08-manual-r03"),
])
def test_general_hardware_overview_covers_all_reviewed_specs(prepared, query, model, source):
    response = prepared[1].search(query, 3, model)
    assert {p.chunk_id for p in response.results} == {
        source + ":model-table", source + ":ambient-temperature", source + ":workload"}
    assert len(response.searched_hardware) == 1


def test_unfamiliar_wording_reaches_semantic_search_and_marks_candidates(prepared, monkeypatch):
    index = prepared[1]
    encode, calls = index.embedder.encode, []
    def counted(texts):
        calls.extend(texts)
        return encode(texts)
    monkeypatch.setattr(index.embedder, "encode", counted)
    query = "Do we rebuild the explanation when somebody opens it?"
    result = index.search(query, 5)
    assert calls == [query]
    assert "semantic_fallback_candidates_only" in result.reason
    assert any(p.chunk_id == "drivepulse-shap-contract-v1:exact-references" for p in result.results)


@pytest.mark.parametrize("query", [
    "What spindle screw torque in Nm does MG07ACA14TA require?",
    "How much does MG07ACA14TA weigh?",
    "What is the price of MG08ACA16TA?",
    "What is the spindle RPM of MG07ACA14TA?",
])
def test_model_identity_alone_is_not_evidence_for_an_unreviewed_fact(prepared, query):
    result = prepared[1].search(query, 5)
    assert result.no_relevant_results and not result.results
    assert "cutoff" in result.reason


def test_semantic_candidates_do_not_claim_the_question_is_covered(prepared):
    response = prepared[1].search("What warranty period does MG07ACA14TA have?", 5)
    assert response.results
    assert "verify the passages support the requested fact" in response.reason
    assert all("warranty" not in p.passage.casefold() for p in response.results)


@pytest.mark.parametrize(("query", "model"), [
    ("Give details for MG09", None),
    ("Give details for MG09ACA18TA", None),
    ("Give details for MG08", HARDWARE[0]),
    ("Give details for MG07 and MG08", None),
    ("Give Samsung NVMe specifications", None),
    ("Explain SMART 250 raw units", None),
    ("Give technical details", "Unsupported model"),
])
def test_fallback_never_bypasses_hardware_or_attribute_boundaries(prepared, monkeypatch, query, model):
    monkeypatch.setattr(prepared[1].embedder, "encode", lambda *_: pytest.fail("Boundary rejection reached embeddings"))
    response = prepared[1].search(query, 5, model)
    assert response.no_relevant_results and not response.results


def test_semantic_fallback_does_not_lower_similarity_cutoff(prepared, monkeypatch):
    import numpy as np
    from drivepulse.knowledge.index import MIN_COSINE
    calls = []
    def unrelated(texts):
        calls.extend(texts)
        return np.zeros((len(texts), 384), dtype=np.float32)
    monkeypatch.setattr(prepared[1].embedder, "encode", unrelated)
    result = prepared[1].search("A genuinely unfamiliar wording", 5)
    assert calls and MIN_COSINE == 0.30
    assert result.no_relevant_results and not result.results


async def test_overview_mcp_result_has_applicable_inspectable_manual_sources(prepared):
    async with Client(build_server(RetrievalBackend(SampleBackend(), prepared[1]))) as client:
        response = await client.call_tool("search_knowledge", {"query": "Provide details for MG07", "top_k": 3})
    assert not response.is_error
    result = response.structured_content
    assert len(result["results"]) == 3
    for p in result["results"]:
        assert p["source_id"] == "toshiba-mg07-manual-r02"
        assert p["hardware"] == [HARDWARE[0]]
        assert prepared[1].resolve(p["chunk_id"])["text"] == p["passage"]
