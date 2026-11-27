"""Evidence-part retrieval, calculation contracts and evaluation isolation."""
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from drivepulse.knowledge.coverage_evaluation import evaluate_coverage
from drivepulse.knowledge.corpus import HARDWARE, reviewed_corpus
from drivepulse.knowledge.index import KnowledgeIndex
from test_knowledge_retrieval import prepared, embedder, CORPUS


@pytest.mark.parametrize(("query", "suffix"), [
    ("What is a saved emitted alert versus a threshold crossing?", "saved-status"),
    ("Can I interpolate absent telemetry or replace NULL with zero?", "missing-data"),
    ("What is slope_7d__smart_5_reallocated_sectors_raw?", "ols-slopes"),
    ("What is std_7d__smart_3_spin_up_time_raw with NULL values?", "rolling-aggregates"),
    ("How is positive_changes_7d__smart_197_pending_sectors_raw calculated?", "positive-transitions"),
])
def test_new_documentation_retrieved_within_bounded_call(prepared, query, suffix):
    result = prepared[1].search(query, 5)
    assert any(p.chunk_id.endswith(":" + suffix) for p in result.results)
    assert len(result.results) <= 5


def test_mixed_known_unknown_identifier_is_explicitly_partial(prepared):
    result = prepared[1].search("SMART 5 and SMART 250 raw units", 5)
    assert not result.no_relevant_results
    assert "partial" in result.reason
    assert any(p.chunk_id.endswith(":smart-5") for p in result.results)
    assert not any(p.chunk_id.endswith(":smart-250") for p in result.results)
    assert prepared[1].search("SMART 250 raw units", 5).no_relevant_results


def test_model_comparison_uses_separate_bounded_calls(prepared):
    index = prepared[1]
    assert index.search("MG07ACA14TA and MG08ACA16TA capacity").no_relevant_results
    for hardware in HARDWARE:
        result = index.search(hardware + " capacity", 3, hardware)
        assert result.results
        assert all(hardware in p.hardware for p in result.results)


def test_recipe_identifiers_cover_all_frozen_dictionary_calculation_fields():
    _, chunks, _ = reviewed_corpus(CORPUS)
    dictionary = CORPUS.parent / "backend/src/drivepulse/prediction/handoff/documentation/feature_dictionary.md"
    prefixes = ("delta_", "slope_", "mean_", "max_", "std_", "positive_changes_", "days_since_last_increase_")
    features = {line.split("|")[2] for line in dictionary.read_text(encoding="utf-8").splitlines()
                if line.startswith("|") and len(line.split("|")) > 3 and line.split("|")[1].isdigit()}
    expected = {f for f in features if f.startswith(prefixes)}
    actual = {i for c in chunks for i in c["identifiers"] if i.startswith(prefixes) and "__smart_" in i}
    assert expected == actual
    assert len(features) == 79


def test_evaluation_questions_are_not_indexed(prepared):
    records = json.dumps([c for c, _ in prepared[1]._rows()])
    assert "coverage-evaluation.json" not in records
    assert "A score of 0.98 means" not in records
    assert "held_out" not in records


def test_version_one_index_fails_without_mutation(prepared, embedder):
    from psycopg.types.json import Jsonb
    from drivepulse.storage.database import connect
    from drivepulse.knowledge.corpus import digest
    path = prepared[0]
    config = dict(prepared[1].configuration, index_version='sqlite-f32-cosine-hybrid-v1')
    with connect(path) as conn:
        conn.execute("INSERT INTO knowledge_indexes VALUES ('legacy',%s,%s,41)", (Jsonb(config),digest(config)))
    with pytest.raises(ValueError, match="Incompatible"):
        KnowledgeIndex(path, embedder, index_id='legacy')
    with connect(path) as conn:
        row = conn.execute("SELECT record,sha256 FROM knowledge_indexes WHERE index_id='legacy'").fetchone()
        assert row == {'record':config,'sha256':digest(config)}


def test_evaluator_requires_all_parts_not_any_hit_and_does_not_score_sql(tmp_path):
    class FakeIndex:
        def _rows(self):
            return [({"chunk_id": "part-a"}, None), ({"chunk_id": "part-b"}, None)]
        def resolve(self, chunk_id):
            return {"text": "part a evidence", "section": "a", "page": None,
                    "source": {"source_id": "source", "title": "reviewed", "url": None,
                               "local_reference": "docs/a.md", "publisher": "project", "version": "1",
                               "hardware": list(HARDWARE), "reuse_constraints": "internal"}}
        def search(self, **call):
            resolved = self.resolve("part-a")
            passage = SimpleNamespace(chunk_id="part-a", passage=resolved["text"], section="a", page=None,
                                      **resolved["source"])
            return SimpleNamespace(results=[passage], reason=None)
    file = tmp_path / "cases.json"
    cases = [dict(id="multipart", split="development", category="derived", kind="documentation",
                  calls=[dict(query="both", top_k=2, drive_model=None)],
                  required_evidence=[dict(part="a", any_of=["part-a"]), dict(part="b", any_of=["part-b"])], structured_tools=[])]
    cases.append({**cases[0], "id": "sql", "kind": "structured", "required_evidence": [], "structured_tools": ["smart_history"]})
    file.write_text(json.dumps({"cases": cases}), encoding="utf-8")
    result = evaluate_coverage(FakeIndex(), file, "development")
    assert result["passed"] == 0 and result["scored_cases"] == 1
    assert result["structured_not_scored"] == 1
    assert result["results"][1]["passed"] is None
    assert result["covered_parts"] == 1 and result["required_parts"] == 2
    assert result["results"][0]["required_parts"][1]["gap"] == "retrieval_miss"
    with pytest.raises(ValueError, match="explicit"):
        evaluate_coverage(FakeIndex(), file, "all")
