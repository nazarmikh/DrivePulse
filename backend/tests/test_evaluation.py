import json

import pytest

from drivepulse.evaluation import runner
from drivepulse.evaluation.backends import BackendConfigError, open_backend
from drivepulse.evaluation.scoring import (
    estimate_cost,
    retrieved_source_ids,
    score_citations,
    score_tool_selection,
)
from drivepulse.mcp.backends import SampleBackend
from fakes import FakeClient, reply, text, tool_use


def question(**fields):
    base = {"id": "q", "category": "single_tool", "prompt": "p", "expected_tools": [], "forbidden_tools": []}
    return {**base, **fields}


# --- scoring -----------------------------------------------------------------


def test_passes_when_expected_tool_called_and_nothing_forbidden():
    q = question(expected_tools=["get_prediction"], forbidden_tools=["search_knowledge"])
    assert score_tool_selection(q, ["get_prediction"]).passed


def test_fails_when_an_expected_tool_is_missing():
    q = question(expected_tools=["get_prediction", "explain_prediction"])
    score = score_tool_selection(q, ["get_prediction"])
    assert not score.passed and score.missing == ["explain_prediction"]
    assert "not called: explain_prediction" in score.reasons()


def test_fails_when_a_forbidden_tool_is_called():
    q = question(expected_tools=["get_prediction"], forbidden_tools=["search_knowledge"])
    score = score_tool_selection(q, ["get_prediction", "search_knowledge"])
    assert not score.passed and score.forbidden_called == ["search_knowledge"]


def test_min_calls_requires_one_call_per_drive():
    q = question(expected_tools=["get_prediction"], min_calls={"get_prediction": 2})
    assert not score_tool_selection(q, ["get_prediction"]).passed
    assert score_tool_selection(q, ["get_prediction", "get_prediction"]).passed


def test_allowed_extras_pass_and_unlisted_extras_are_reported_without_failing():
    q = question(expected_tools=["get_prediction"], allowed_extra_tools=["get_model_performance"])
    score = score_tool_selection(q, ["get_prediction", "get_model_performance", "get_smart_history"])
    assert score.passed
    assert score.extras == ["get_smart_history"]


def test_no_tool_question_passes_only_without_tool_calls():
    q = question(category="no_tool", forbidden_tools=["get_prediction"])
    assert score_tool_selection(q, []).passed
    assert not score_tool_selection(q, ["get_prediction"]).passed


def test_cost_estimate_uses_known_prices_and_returns_none_for_unknown_models():
    assert estimate_cost("claude-haiku-5-5", 1_000_000, 1_000_000) == pytest.approx(0.60)
    assert estimate_cost("some-other-model", 10, 10) is None


# --- question loading --------------------------------------------------------


def write_questions(tmp_path, questions, wrapped=True):
    path = tmp_path / "questions.json"
    path.write_text(json.dumps({"status": "sample", "questions": questions} if wrapped else questions))
    return path


def test_loads_wrapped_and_plain_question_files(tmp_path):
    items = [question(id="a"), question(id="b")]
    assert [q["id"] for q in runner.load_questions(write_questions(tmp_path, items))] == ["a", "b"]
    assert len(runner.load_questions(write_questions(tmp_path, items, wrapped=False))) == 2


def test_duplicate_ids_are_rejected(tmp_path):
    with pytest.raises(ValueError, match="unique"):
        runner.load_questions(write_questions(tmp_path, [question(id="a"), question(id="a")]))


def test_selection_by_ids_category_and_limit():
    items = [question(id="a"), question(id="b", category="abstention"), question(id="c")]
    assert [q["id"] for q in runner.select_questions(items, ids=["b", "c"])] == ["b", "c"]
    assert [q["id"] for q in runner.select_questions(items, categories=["abstention"])] == ["b"]
    assert [q["id"] for q in runner.select_questions(items, limit=2)] == ["a", "b"]
    with pytest.raises(ValueError, match="Unknown question IDs: zzz"):
        runner.select_questions(items, ids=["zzz"])


# --- end to end with a scripted model ------------------------------------------


async def test_run_questions_scores_tools_and_reports_usage():
    items = [
        question(id="ok", expected_tools=["get_prediction"], forbidden_tools=["search_knowledge"],
                 expected_behavior=["Reports the score"]),
        question(id="bad", expected_tools=["get_model_performance"]),
    ]
    fake = FakeClient(
        reply(tool_use("1", "get_prediction", drive_id="SAMPLE-FAILING-1"), tokens=(100, 10)),
        reply(text("Flagged."), tokens=(120, 20)),
        reply(text("I do not know."), tokens=(50, 5)),
    )
    records = await runner.run_questions(
        items, client=fake, model="claude-haiku-5-5", effort="low", max_tokens=1000, max_tool_calls=4,
        backend=SampleBackend(),
    )

    assert [r["tool_selection"]["passed"] for r in records] == [True, False]
    assert records[0]["answer"] == "Flagged."
    assert records[0]["usage"]["input_tokens"] == 220
    assert records[0]["needs_review"] and not records[1]["needs_review"]
    assert records[1]["tool_selection"]["reasons"] == ["not called: get_model_performance"]

    summary = runner.summarize(records)
    assert summary["tool_selection_passed"] == 1 and summary["questions"] == 2
    assert summary["by_category"]["single_tool"] == {"passed": 1, "total": 2}
    assert summary["estimated_cost_usd"] > 0

    report = runner.format_report(records, summary)
    assert "bad: not called: get_model_performance" in report
    assert "1 answers need review" in report


def test_review_file_lists_checks_for_answers_needing_review(tmp_path):
    record = {
        "id": "abstain-01", "category": "abstention", "prompt": "Risk for ZZZ?", "answer": "Not found.",
        "tool_calls": [{"name": "get_prediction"}], "needs_review": True, "must_abstain": True,
        "expected_behavior": ["Does not invent a score"], "citation_status": None,
        "numbers": {"passed": False, "checked": 3, "unsupported": ["0.42"], "derived": ["0.01"],
                    "review": ["2026-05-10 (inside the evidence window, not in the evidence)"]},
    }
    skipped = {**record, "id": "skip", "needs_review": False}
    path = tmp_path / "review.md"
    runner.write_review([record, skipped], path)

    content = path.read_text(encoding="utf-8")
    assert "## abstain-01" in content and "skip" not in content
    assert "- [ ] Abstains" in content and "- [ ] Does not invent a score" in content
    assert "Numbers not found in the evidence: 0.42" in content and "derived from supported values: 0.01" in content and "dates needing review: 2026-05-10" in content


def test_dry_run_makes_no_api_calls_and_shows_the_estimate(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    monkeypatch.chdir(tmp_path)
    path = write_questions(tmp_path, [question(id="a"), question(id="b")])

    def fail(*args, **kwargs):
        raise AssertionError("the dry run must not create an API client")

    monkeypatch.setattr(runner, "create_client", fail)
    assert runner.main(["--questions", str(path), "--dry-run"]) == 0

    out = capsys.readouterr().out
    assert "2 questions with claude-haiku-5-5" in out
    assert "Rough cost estimate: $" in out and "No API calls were made." in out


# --- citations -----------------------------------------------------------------

KNOWN = ("toshiba-mg07-manual-r02", "smartmontools-smartctl-7-5")


def search_call(*source_ids, is_error=False):
    results = [{"source_id": sid, "passage": "..."} for sid in source_ids]
    return {"name": "search_knowledge", "result": json.dumps({"results": results}), "is_error": is_error}


def test_retrieved_sources_come_from_successful_search_calls_only():
    calls = [
        search_call("toshiba-mg07-manual-r02"),
        search_call("smartmontools-smartctl-7-5", is_error=True),
        {"name": "get_prediction", "result": "{}", "is_error": False},
        {"name": "search_knowledge", "result": "not json", "is_error": False},
    ]
    assert retrieved_source_ids(calls) == {"toshiba-mg07-manual-r02"}


def test_citation_passes_when_expected_sources_are_cited_and_were_retrieved():
    q = question(expected_sources=["toshiba-mg07-manual-r02"])
    answer = "MG07ACA14TA uses 4Kn [toshiba-mg07-manual-r02, p.3]."
    assert score_citations(q, answer, {"toshiba-mg07-manual-r02"}, KNOWN).passed


def test_citation_fails_when_an_expected_source_is_not_cited():
    q = question(expected_sources=["toshiba-mg07-manual-r02"])
    score = score_citations(q, "It uses 4Kn.", {"toshiba-mg07-manual-r02"}, KNOWN)
    assert not score.passed and score.missing == ["toshiba-mg07-manual-r02"]


def test_citation_fails_when_a_reviewed_source_is_cited_without_being_retrieved():
    q = question(expected_sources=[])
    score = score_citations(q, "See smartmontools-smartctl-7-5.", set(), KNOWN)
    assert not score.passed and score.not_retrieved == ["smartmontools-smartctl-7-5"]
    assert "never retrieved" in score.reasons()[0]


def test_no_expected_sources_and_no_citations_passes():
    assert score_citations(question(), "I could not find that.", set(), KNOWN).passed


async def test_citations_are_scored_only_when_retrieval_is_enabled():
    q = question(id="doc", expected_tools=["search_knowledge"], expected_sources=["toshiba-mg07-manual-r02"])
    reply_with = lambda: FakeClient(
        reply(tool_use("1", "search_knowledge", query="sector format")), reply(text("4Kn."))
    )
    off = await runner.run_questions(
        [q], client=reply_with(), model="m", effort="low", max_tokens=100, max_tool_calls=3,
        backend=SampleBackend(), retrieval_enabled=False,
    )
    on = await runner.run_questions(
        [q], client=reply_with(), model="m", effort="low", max_tokens=100, max_tool_calls=3,
        backend=SampleBackend(), retrieval_enabled=True,
    )
    assert off[0]["citations"] is None
    assert on[0]["citations"]["passed"] is False
    assert on[0]["citations"]["expected"] == ["toshiba-mg07-manual-r02"]
    summary = runner.summarize(on)
    assert (summary["citations_passed"], summary["citations_scored"]) == (0, 1)
    assert "Citations: 0 / 1 passed" in runner.format_report(on, summary)


# --- backend selection ---------------------------------------------------------


def test_sample_backend_needs_no_configuration():
    with open_backend("sample", environ={}) as opened:
        assert opened.mode == "sample" and not opened.retrieval and isinstance(opened.backend, SampleBackend)


def test_postgres_backend_names_every_missing_variable():
    with pytest.raises(BackendConfigError) as error:
        with open_backend("postgres", environ={"DRIVEPULSE_DATABASE_URL": "postgresql://x"}):
            pass
    message = str(error.value)
    assert "DRIVEPULSE_SOURCE_ID" in message and "DRIVEPULSE_ALERT_STREAM_ID" in message
    assert "DRIVEPULSE_DATABASE_URL" not in message


def test_unknown_backend_is_rejected():
    with pytest.raises(BackendConfigError, match="Unknown backend"):
        with open_backend("mongo", environ={}):
            pass


def test_questions_are_selected_by_their_backend_unless_ids_are_explicit():
    items = [question(id="s1"), question(id="s2", backend="sample"), question(id="p1", backend="postgres")]
    assert [q["id"] for q in runner.select_questions(items, backend="sample")] == ["s1", "s2"]
    assert [q["id"] for q in runner.select_questions(items, backend="postgres")] == ["p1"]
    assert [q["id"] for q in runner.select_questions(items, ids=["p1"], backend="sample")] == ["p1"]


# --- number check in the run ------------------------------------------------------


async def test_numbers_are_checked_against_the_tool_results_of_the_run():
    fake = FakeClient(
        reply(tool_use("1", "get_prediction", drive_id="SAMPLE-FAILING-1")),
        reply(text("The score is 0.91, but I also recall 0.77 and 2026-01-02.")),
    )
    records = await runner.run_questions(
        [question(id="n", expected_tools=["get_prediction"])], client=fake, model="m", effort="low",
        max_tokens=100, max_tool_calls=3, backend=SampleBackend(),
    )
    numbers = records[0]["numbers"]
    assert numbers["passed"] is False
    assert numbers["unsupported"] == ["2026-01-02", "0.77"] and numbers["checked"] == 3
    summary = runner.summarize(records)
    assert summary["answers_with_unsupported_numbers"] == 1
    assert "n: 2026-01-02, 0.77" in runner.format_report(records, summary)


async def test_numbers_in_tool_descriptions_count_as_evidence():
    fake = FakeClient(reply(text("The demo exports SMART 192, 193 and 4242 attributes.")))
    records = await runner.run_questions(
        [question(id="d")], client=fake, model="m", effort="low", max_tokens=100, max_tool_calls=3,
        backend=SampleBackend(),
    )
    assert records[0]["numbers"]["unsupported"] == ["4242"]  # 192 and 193 appear in a tool description


def test_questions_can_be_selected_by_tier():
    items = [question(id="b1"), question(id="h1", tier="hard"), question(id="b2", tier="base")]
    assert [q["id"] for q in runner.select_questions(items, tier="hard")] == ["h1"]
    assert [q["id"] for q in runner.select_questions(items, tier="base")] == ["b1", "b2"]
    assert len(runner.select_questions(items)) == 3
