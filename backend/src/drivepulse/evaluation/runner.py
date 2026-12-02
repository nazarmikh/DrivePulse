"""Run the evaluation questions through the agent and score tool selection.

Usage (from the repository root):
    python -m drivepulse.evaluation --dry-run
    python -m drivepulse.evaluation --ids single-01 multi-01
    python -m drivepulse.evaluation --effort low
"""

import argparse
import asyncio
import json
import logging
import os
from collections import defaultdict
from dataclasses import asdict
from datetime import datetime
from pathlib import Path

from mcp import Client

from drivepulse.chat.agent import DEFAULT_MAX_TOOL_CALLS, AgentResult, run_agent
from drivepulse.chat.llm import create_client
from drivepulse.chat.api.budgets import BudgetExceeded
from drivepulse.config import load_settings
from drivepulse.evaluation.backends import BackendConfigError, open_backend
from drivepulse.chat.prompts import SYSTEM_PROMPT
from drivepulse.evaluation.expected import score_expected
from drivepulse.evaluation.numbers import check_numbers
from drivepulse.evaluation.scoring import (
    estimate_cost,
    retrieved_source_ids,
    score_citations,
    score_tool_selection,
)
from drivepulse.knowledge.corpus import SOURCE_IDS
from drivepulse.mcp.server import build_server

DEFAULT_QUESTIONS = "evaluation/questions.json"
DEFAULT_RESULTS = "evaluation/results"
# Rough per-question token usage (input, output) used only for the --dry-run estimate.
ESTIMATED_TOKENS_PER_QUESTION = (12_000, 1_500)


def load_questions(path: Path) -> list[dict]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    questions = data["questions"] if isinstance(data, dict) else data
    ids = [q["id"] for q in questions]
    if len(ids) != len(set(ids)):
        raise ValueError("Question IDs must be unique")
    return questions


def select_questions(questions, ids=None, categories=None, limit=None, backend=None, tier=None) -> list[dict]:
    """Pick questions. With `backend` set and no explicit IDs, only questions written for that
    backend run; a question without a `backend` field is a sample-backend question."""
    selected = questions
    if backend and not ids:
        selected = [q for q in selected if q.get("backend", "sample") == backend]
    if ids:
        unknown = set(ids) - {q["id"] for q in questions}
        if unknown:
            raise ValueError("Unknown question IDs: " + ", ".join(sorted(unknown)))
        selected = [q for q in selected if q["id"] in ids]
    if categories:
        selected = [q for q in selected if q["category"] in categories]
    if tier:  # questions without a `tier` field are the "base" tier
        selected = [q for q in selected if q.get("tier", "base") == tier]
    return selected[:limit] if limit else selected


def build_record(
    question: dict,
    result: AgentResult,
    model: str,
    effort: str,
    retrieval_enabled: bool = False,
    tool_descriptions=(),
) -> dict:
    called = [call.name for call in result.tool_calls]
    score = score_tool_selection(question, called)
    calls = [asdict(call) for call in result.tool_calls]
    citations = None
    if retrieval_enabled:
        retrieved = retrieved_source_ids(calls)
        citation = score_citations(question, result.answer, retrieved, SOURCE_IDS)
        citations = {
            "passed": citation.passed,
            "expected": question.get("expected_sources") or [],
            "cited": citation.cited,
            "retrieved": sorted(retrieved),
            "reasons": citation.reasons(),
        }
    # The assistant is also told facts by the tool descriptions it receives, for example which SMART IDs exist.
    sources = [question["prompt"], SYSTEM_PROMPT, *tool_descriptions]
    sources += [f"{json.dumps(call['arguments'])} {call['result']}" for call in calls]
    numbers = check_numbers(result.answer, sources)
    expected = score_expected(question, result.answer)
    return {
        "id": question["id"],
        "category": question["category"],
        "prompt": question["prompt"],
        "model": model,
        "effort": effort,
        "answer": result.answer,
        "stop_reason": result.stop_reason,
        "limit_reached": result.limit_reached,
        "tool_calls": calls,
        "tool_selection": {"passed": score.passed, "reasons": score.reasons(), "extras": score.extras},
        "needs_review": bool(question.get("expected_behavior") or question.get("must_abstain")),
        "must_abstain": bool(question.get("must_abstain")),
        "expected_behavior": question.get("expected_behavior", []),
        "citation_status": question.get("citation_status"),
        "citations": citations,
        "expected": None if expected is None else {
            "passed": expected.passed,
            "checked": expected.checked,
            "missing": expected.missing,
        },
        "numbers": {
            "passed": numbers.passed,
            "checked": numbers.checked,
            "unsupported": numbers.unsupported,
            "derived": numbers.derived,
            "review": numbers.review,
        },
        "usage": {
            "model_calls": result.model_calls,
            "input_tokens": result.input_tokens,
            "output_tokens": result.output_tokens,
            "estimated_cost_usd": estimate_cost(model, result.input_tokens, result.output_tokens),
        },
    }


def summarize(records: list[dict]) -> dict:
    by_category = defaultdict(lambda: [0, 0])
    for record in records:
        by_category[record["category"]][0] += record["tool_selection"]["passed"]
        by_category[record["category"]][1] += 1
    costs = [r["usage"]["estimated_cost_usd"] for r in records]
    scored = [r for r in records if r.get("citations")]
    with_expected = [r for r in records if r.get("expected")]
    return {
        "expected_scored": len(with_expected),
        "expected_passed": sum(r["expected"]["passed"] for r in with_expected),
        "numbers_checked": sum(r["numbers"]["checked"] for r in records),
        "answers_with_unsupported_numbers": sum(not r["numbers"]["passed"] for r in records),
        "citations_passed": sum(r["citations"]["passed"] for r in scored),
        "citations_scored": len(scored),
        "questions": len(records),
        "tool_selection_passed": sum(r["tool_selection"]["passed"] for r in records),
        "by_category": {name: {"passed": p, "total": t} for name, (p, t) in by_category.items()},
        "input_tokens": sum(r["usage"]["input_tokens"] for r in records),
        "output_tokens": sum(r["usage"]["output_tokens"] for r in records),
        "estimated_cost_usd": None if None in costs else sum(costs),
    }


def format_report(records: list[dict], summary: dict) -> str:
    lines = ["", f"{'category':<14}{'tool selection':>16}", "-" * 30]
    for name, counts in sorted(summary["by_category"].items()):
        lines.append(f"{name:<14}{counts['passed']:>8} / {counts['total']:<5}")
    lines += ["-" * 30, f"{'all':<14}{summary['tool_selection_passed']:>8} / {summary['questions']:<5}"]
    failures = [r for r in records if not r["tool_selection"]["passed"]]
    if failures:
        lines += ["", "Tool selection failures:"]
        for r in failures:
            called = ", ".join(c["name"] for c in r["tool_calls"]) or "none"
            lines.append(f"  {r['id']}: {'; '.join(r['tool_selection']['reasons'])} (called: {called})")
    extras = [r for r in records if r["tool_selection"]["extras"]]
    if extras:
        lines += ["", "Extra tools called (not counted as failures):"]
        lines += [f"  {r['id']}: {', '.join(r['tool_selection']['extras'])}" for r in extras]
    if summary["citations_scored"]:
        lines += ["", f"Citations: {summary['citations_passed']} / {summary['citations_scored']} passed"]
        for r in records:
            if r.get("citations") and not r["citations"]["passed"]:
                lines.append(f"  {r['id']}: {'; '.join(r['citations']['reasons'])}")
    if summary["expected_scored"]:
        lines += ["", f"Expected values: {summary['expected_passed']} / {summary['expected_scored']} answers correct"]
        for r in records:
            if r.get("expected") and not r["expected"]["passed"]:
                lines.append(f"  {r['id']}: missing {'; '.join(r['expected']['missing'])}")
    flagged = [r for r in records if not r["numbers"]["passed"]]
    lines += [
        "",
        f"Number check: {summary['numbers_checked']} numbers and dates checked, "
        f"{len(flagged)} answers with values not found in the evidence",
    ]
    for r in flagged:
        items = r["numbers"]["unsupported"] + [f"{d} [review]" for d in r["numbers"].get("review", [])]
        lines.append(f"  {r['id']}: {', '.join(items)}")
    limited = [r["id"] for r in records if r["limit_reached"]]
    if limited:
        lines += ["", "Tool call limit reached: " + ", ".join(limited)]
    cost = summary["estimated_cost_usd"]
    lines += [
        "",
        f"Tokens: {summary['input_tokens']} in / {summary['output_tokens']} out"
        + (f" | estimated cost ${cost:.4f}" if cost is not None else " | cost unknown for this model"),
    ]
    review = sum(r["needs_review"] for r in records)
    lines.append(f"{review} answers need review for abstention and grounding (see review.md).")
    return "\n".join(lines)


def write_review(records: list[dict], path: Path) -> None:
    """Markdown checklist for judging abstention and grounding by hand."""
    parts = ["# Answers to review\n"]
    for r in (r for r in records if r["needs_review"]):
        calls = ", ".join(c["name"] for c in r["tool_calls"]) or "none"
        parts += [
            f"## {r['id']} ({r['category']})",
            f"**Prompt:** {r['prompt']}",
            f"**Tools called:** {calls}",
            f"**Answer:**\n\n{r['answer'] or '(empty)'}\n",
            "**Checks:**",
        ]
        if r["must_abstain"]:
            parts.append("- [ ] Abstains: says evidence is missing or the request is out of scope, with no fabricated value")
        parts += [f"- [ ] {check}" for check in r["expected_behavior"]]
        numbers = r["numbers"]
        if numbers["unsupported"] or numbers["derived"] or numbers.get("review"):
            parts.append(
                "- Numbers not found in the evidence: " + (", ".join(numbers["unsupported"]) or "none")
                + (f" (derived from supported values: {', '.join(numbers['derived'])})" if numbers["derived"] else "")
                + (f"; dates needing review: {', '.join(numbers['review'])}" if numbers.get("review") else "")
            )
        if r.get("expected"):
            e = r["expected"]
            parts.append(f"- Expected values: {'pass' if e['passed'] else 'FAIL, missing ' + '; '.join(e['missing'])}")
        if r.get("citations"):
            c = r["citations"]
            parts.append(f"- Citations: {'pass' if c['passed'] else 'FAIL'} (expected {c['expected'] or 'none'}, cited {c['cited'] or 'none'}, retrieved {c['retrieved'] or 'none'})")
        elif r["citation_status"] == "pending_sources":
            parts.append("- (citations pending: no expected sources yet)")
        parts.append("")
    path.write_text("\n".join(parts), encoding="utf-8")


async def run_questions(
    questions, *, client, model, effort, max_tokens, max_tool_calls, backend, retrieval_enabled=False
):
    records = []
    async with Client(build_server(backend)) as mcp_client:
        listed = await mcp_client.list_tools()
        descriptions = [tool.description or "" for tool in listed.tools]
        for number, question in enumerate(questions, 1):
            result = await run_agent(
                question["prompt"],
                client=client,
                mcp_client=mcp_client,
                model=model,
                max_tokens=max_tokens,
                effort=effort,
                max_tool_calls=max_tool_calls,
            )
            record = build_record(question, result, model, effort, retrieval_enabled, descriptions)
            records.append(record)
            mark = "pass" if record["tool_selection"]["passed"] else "FAIL"
            print(f"[{number}/{len(questions)}] {question['id']}: tool selection {mark}", flush=True)
    return records


def parse_args(argv=None):
    parser = argparse.ArgumentParser(prog="python -m drivepulse.evaluation", description=__doc__)
    parser.add_argument("--questions", default=DEFAULT_QUESTIONS, type=Path)
    parser.add_argument("--results-dir", default=DEFAULT_RESULTS, type=Path)
    parser.add_argument("--ids", nargs="+", help="run only these question IDs")
    parser.add_argument("--category", nargs="+", help="run only these categories")
    parser.add_argument("--tier", help="run only this tier of questions: base or hard")
    parser.add_argument("--limit", type=int, help="run at most this many questions")
    parser.add_argument("--model", help="override LLM_MODEL")
    parser.add_argument("--effort", help="override LLM_EFFORT (low, medium, high, xhigh, max)")
    parser.add_argument("--backend", choices=["sample", "postgres"], default="sample", help="evidence backend (postgres reads DRIVEPULSE_* variables; set DRIVEPULSE_KNOWLEDGE_INDEX_ID to attach PostgreSQL reviewed documents; legacy MiniLM also needs DRIVEPULSE_EMBEDDING_DIR)")
    parser.add_argument("--path", choices=["direct", "chat"], default="direct", help="direct agent loop, or the chat service a user's question goes through (needs --backend postgres and a database no other chat service is using)")
    parser.add_argument("--max-tool-calls", type=int, default=DEFAULT_MAX_TOOL_CALLS)
    parser.add_argument("--dry-run", action="store_true", help="list the questions and estimated cost; no API calls")
    return parser.parse_args(argv)


def main(argv=None) -> int:
    args = parse_args(argv)
    for name in ("httpx", "httpx2"):  # the Anthropic SDK logs every API call at INFO
        logging.getLogger(name).setLevel(logging.WARNING)
    settings = load_settings()
    model = args.model or settings.llm_model
    effort = args.effort or settings.llm_effort
    questions = select_questions(
        load_questions(args.questions), args.ids, args.category, args.limit, args.backend, args.tier
    )
    if not questions:
        print("No questions selected.")
        return 1

    if args.dry_run:
        estimate = estimate_cost(model, *(n * len(questions) for n in ESTIMATED_TOKENS_PER_QUESTION))
        print(f"{len(questions)} questions with {model} at effort '{effort}' on the {args.backend} backend:")
        print("\n".join(f"  {q['id']} ({q['category']})" for q in questions))
        print("Rough cost estimate: " + (f"${estimate:.2f}" if estimate is not None else "unknown model price"))
        print("No API calls were made.")
        return 0

    if args.path == "chat" and args.backend != "postgres":
        print("The chat path needs the stored evidence: use --backend postgres.")
        return 2
    if args.path == "direct" and any(q.get("follow_ups") for q in questions):
        print("Multi-turn questions (with follow_ups) need --path chat.")
        return 2
    try:
        with open_backend(args.backend) as opened:
            print(f"Backend: {opened.mode}; document retrieval {'on' if opened.retrieval else 'off'}; path: {args.path}")
            if args.path == "chat":
                from drivepulse.evaluation.chat_path import run_questions_through_chat

                records = asyncio.run(
                    run_questions_through_chat(
                        questions,
                        opened=opened,
                        database_url=os.environ["DRIVEPULSE_DATABASE_URL"],
                        api_key=settings.anthropic_api_key.get_secret_value(),
                        model=model,
                        effort=effort,
                    )
                )
            else:
                records = asyncio.run(
                    run_questions(
                        questions,
                        client=create_client(settings),
                        model=model,
                        effort=effort,
                        max_tokens=settings.llm_max_tokens,
                        max_tool_calls=args.max_tool_calls,
                        backend=opened.backend,
                        retrieval_enabled=opened.retrieval,
                    )
                )
    except BackendConfigError as error:
        print(f"Cannot start the {args.backend} backend: {error}")
        return 2
    except BudgetExceeded as error:
        print(f'Project allowance blocked this request: {error.code}. No further model call was made.')
        return 2
    except RuntimeError as error:  # the chat service allows one coordinator per database
        print(f"Cannot start the chat service: {error}. Stop other chat servers on this database or use a separate one.")
        return 2
    run_dir = args.results_dir / datetime.now().strftime("%Y%m%d-%H%M%S")
    run_dir.mkdir(parents=True, exist_ok=True)
    for record in records:
        (run_dir / f"{record['id']}.json").write_text(json.dumps(record, indent=2), encoding="utf-8")
    summary = summarize(records)
    (run_dir / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    write_review(records, run_dir / "review.md")
    print(format_report(records, summary))
    print(f"\nResults saved to {run_dir}")
    return 0
