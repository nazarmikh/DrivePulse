"""Measure the number check with mutation tests: corrupt one fact in an answer the check accepted
and see whether the check now flags it.

Usage (from the repository root):
    python -m drivepulse.evaluation.mutation evaluation/results/20261019-164903 --limit 40
"""

import argparse
import asyncio
import json
import re
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

from drivepulse.evaluation.numbers import (
    DATE,
    HEX,
    IDENTIFIER,
    NUMBER,
    SMALL_INTEGER,
    NumberCheck,
    check_numbers,
)

KINDS = ("digit", "scale", "sign", "date", "swap")


@dataclass
class Mutation:
    kind: str
    original: str
    replacement: str
    answer: str


def _blank(match: re.Match) -> str:
    return " " * len(match.group(0))


def _masked(text: str) -> str:
    """The text with dates, hashes and identifiers blanked out, keeping every position."""
    text = text.replace("−", "-").replace("–", "-")
    for pattern in (DATE, HEX, IDENTIFIER):
        text = pattern.sub(_blank, text)
    return text


def _checkable(token: str) -> bool:
    """True for numbers the check actually examines (not plain small integers)."""
    body = token.rstrip("%").lstrip("+-").replace(",", "")
    if not body:
        return False
    plain_integer = re.fullmatch(r"\d+", body) is not None and not token.endswith("%")
    try:
        return not (plain_integer and Decimal(body) <= SMALL_INTEGER)
    except ArithmeticError:
        return False


def _replace(answer: str, start: int, end: int, new: str) -> str:
    return answer[:start] + new + answer[end:]


def _digit(token: str) -> str | None:
    """Raise the last digit by one (9 becomes 0), keeping the format."""
    for index in range(len(token) - 1, -1, -1):
        if token[index].isdigit():
            return token[:index] + str((int(token[index]) + 1) % 10) + token[index + 1 :]
    return None


def _scale(token: str) -> str | None:
    """Move the decimal point one place right, or append a zero to an integer."""
    body = token.rstrip("%")
    suffix = token[len(body) :]
    if "e" in body.lower() or "," in body:
        return None
    if "." in body:
        whole, fraction = body.split(".")
        if not fraction:
            return None
        return whole + fraction[0] + ("." + fraction[1:] if len(fraction) > 1 else "") + suffix
    return body + "0" + suffix


def _sign(token: str) -> str:
    """Flip an explicit sign, or add a minus to an unsigned number."""
    if token[0] == "-":
        return "+" + token[1:]
    if token[0] == "+":
        return "-" + token[1:]
    return "-" + token


def _shift_date(text: str, days: int = 3) -> str:
    return (date.fromisoformat(text) + timedelta(days=days)).isoformat()


def mutations(answer: str, accepted: set[str], evidence_dates: set[str]) -> list[Mutation]:
    """One mutation per accepted number or date and kind. `accepted` holds the number texts the check
    supported in the original answer; mutating anything else would not test the check."""
    found = []
    masked = _masked(answer)
    tokens = [(m.start(), m.end(), m.group(0)) for m in NUMBER.finditer(masked)]
    tokens = [(s, e, t) for s, e, t in tokens if t in accepted and _checkable(t)]
    for start, end, token in tokens:
        for kind, new in (("digit", _digit(token)), ("scale", _scale(token)), ("sign", _sign(token))):
            if new and new != token:
                found.append(Mutation(kind, token, new, _replace(answer, start, end, new)))
    # Swap each accepted number with the next different accepted one.
    for (s1, e1, t1), (s2, e2, t2) in zip(tokens, tokens[1:]):
        if t1.lstrip("+-") != t2.lstrip("+-"):
            swapped = _replace(_replace(answer, s2, e2, t1), s1, e1, t2)
            found.append(Mutation("swap", f"{t1} <-> {t2}", f"{t2} <-> {t1}", swapped))
    for match in DATE.finditer(answer):
        if match.group(0) in evidence_dates:
            for offset in (3, -3):
                try:
                    new = _shift_date(match.group(0), offset)
                except ValueError:
                    continue
                if new not in evidence_dates:
                    found.append(Mutation("date", match.group(0), new, _replace(answer, match.start(), match.end(), new)))
                    break
    return found


def _flagged(check: NumberCheck) -> set[str]:
    return set(check.unsupported) | {r.split(" (")[0] for r in check.review}


def accepted_numbers(answer: str, sources: list[str], check: NumberCheck) -> set[str]:
    """Number texts in the answer that the check supported directly (neither unsupported nor derived)."""
    skipped = set(check.unsupported) | {d.split(" (")[0] for d in check.derived}
    return {m.group(0) for m in NUMBER.finditer(_masked(answer))} - skipped


@dataclass
class Outcome:
    mutation: Mutation
    caught: bool
    how: str  # "flagged", "derived" (explained away as computed), or "passed"


def run_mutations(answer: str, sources: list[str]) -> list[Outcome]:
    baseline = check_numbers(answer, sources)
    source_dates = set(DATE.findall("\n".join(sources)))
    outcomes = []
    for mutation in mutations(answer, accepted_numbers(answer, sources, baseline), source_dates):
        mutated = check_numbers(mutation.answer, sources)
        new_flags = _flagged(mutated) - _flagged(baseline)
        if new_flags:
            outcomes.append(Outcome(mutation, True, "flagged"))
        elif len(mutated.derived) > len(baseline.derived):
            outcomes.append(Outcome(mutation, False, "derived"))
        else:
            outcomes.append(Outcome(mutation, False, "passed"))
    return outcomes


def report(outcomes: list[Outcome], examples: int = 5) -> str:
    by_kind = defaultdict(list)
    for outcome in outcomes:
        by_kind[outcome.mutation.kind].append(outcome)
    lines = [f"{'mutation':<8}{'tried':>8}{'caught':>8}{'rate':>8}{'missed as derived':>20}{'missed (passed)':>17}"]
    for kind in KINDS:
        items = by_kind.get(kind, [])
        if not items:
            continue
        caught = sum(o.caught for o in items)
        derived = sum(o.how == "derived" for o in items)
        lines.append(
            f"{kind:<8}{len(items):>8}{caught:>8}{100 * caught / len(items):>7.0f}%"
            f"{derived:>20}{len(items) - caught - derived:>17}"
        )
    total = len(outcomes)
    caught = sum(o.caught for o in outcomes)
    lines.append(f"{'all':<8}{total:>8}{caught:>8}{100 * caught / max(total, 1):>7.0f}%")
    for kind in KINDS:
        missed = [o for o in by_kind.get(kind, []) if not o.caught][:examples]
        if missed:
            lines += ["", f"Missed {kind} mutations (examples):"]
            lines += [f"  {o.mutation.original} -> {o.mutation.replacement}  [{o.how}]" for o in missed]
    return "\n".join(lines)


def load_records(root: Path, limit: int | None = None) -> list[dict]:
    records = []
    for path in sorted(root.rglob("*.json")):
        if path.name == "summary.json":
            continue
        try:
            record = json.loads(path.read_text(encoding="utf-8"))
        except ValueError:
            continue
        if "answer" in record and "tool_calls" in record:
            records.append(record)
    return records[:limit] if limit else records


def sources_of(record: dict, descriptions: list[str]) -> list[str]:
    from drivepulse.chat.prompts import SYSTEM_PROMPT

    sources = [record["prompt"], SYSTEM_PROMPT, *descriptions]
    return sources + [f"{json.dumps(c['arguments'])} {c['result']}" for c in record["tool_calls"]]


async def _tool_descriptions() -> list[str]:
    from mcp import Client

    from drivepulse.mcp.backends import SampleBackend
    from drivepulse.mcp.server import build_server

    async with Client(build_server(SampleBackend())) as client:
        return [tool.description or "" for tool in (await client.list_tools()).tools]


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="python -m drivepulse.evaluation.mutation", description=__doc__)
    parser.add_argument("results", type=Path, help="a results folder (records are found recursively)")
    parser.add_argument("--limit", type=int, help="use at most this many answers")
    parser.add_argument("--examples", type=int, default=5, help="missed examples to show per mutation type")
    args = parser.parse_args(argv)
    records = load_records(args.results, args.limit)
    if not records:
        print("No saved answers found.")
        return 1
    descriptions = asyncio.run(_tool_descriptions())
    outcomes = []
    for record in records:
        outcomes += run_mutations(record["answer"], sources_of(record, descriptions))
    print(f"{len(records)} answers, {len(outcomes)} mutations\n")
    print(report(outcomes, args.examples))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
