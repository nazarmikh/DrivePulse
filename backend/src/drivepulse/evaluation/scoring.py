"""Automatic scoring of tool selection, and cost estimation."""

import json
from collections import Counter
from dataclasses import dataclass, field

# USD per million tokens (input, output), standard rates. Check the provider's pricing page.
# Haiku 5.5 prices apply to prompts up to 100K tokens, which these questions stay under.
PRICES = {
    "claude-haiku-5-5": (0.10, 0.50),
    "claude-sonnet-5-5": (2.00, 10.00),
}


@dataclass
class ToolScore:
    passed: bool
    missing: list[str] = field(default_factory=list)
    forbidden_called: list[str] = field(default_factory=list)
    too_few_calls: dict[str, int] = field(default_factory=dict)
    extras: list[str] = field(default_factory=list)

    def reasons(self) -> list[str]:
        reasons = []
        if self.missing:
            reasons.append("not called: " + ", ".join(self.missing))
        if self.forbidden_called:
            reasons.append("forbidden called: " + ", ".join(self.forbidden_called))
        for name, wanted in self.too_few_calls.items():
            reasons.append(f"{name} needed at least {wanted} calls")
        return reasons


def score_tool_selection(question: dict, called: list[str]) -> ToolScore:
    """Pass when every expected tool was called (at least `min_calls` times) and no
    forbidden tool was called. Tools outside the expected and allowed sets are reported
    as extras and do not fail the question."""
    counts = Counter(called)
    expected = list(question.get("expected_tools", []))
    forbidden = set(question.get("forbidden_tools", []))
    allowed = set(expected) | set(question.get("allowed_extra_tools", []))

    missing = [name for name in expected if counts[name] == 0]
    too_few = {
        name: wanted
        for name, wanted in question.get("min_calls", {}).items()
        if counts[name] < wanted
    }
    forbidden_called = sorted(name for name in counts if name in forbidden)
    extras = sorted(name for name in counts if name not in allowed and name not in forbidden)
    passed = not (missing or too_few or forbidden_called)
    return ToolScore(passed, missing, forbidden_called, too_few, extras)


def estimate_cost(model: str, input_tokens: int, output_tokens: int) -> float | None:
    """Estimated USD cost, or None when the model's price is not known."""
    price = PRICES.get(model)
    if price is None:
        return None
    return (input_tokens * price[0] + output_tokens * price[1]) / 1_000_000


@dataclass
class CitationScore:
    passed: bool
    cited: list[str] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)
    not_retrieved: list[str] = field(default_factory=list)

    def reasons(self) -> list[str]:
        reasons = []
        if self.missing:
            reasons.append("expected sources not cited: " + ", ".join(self.missing))
        if self.not_retrieved:
            reasons.append("cited but never retrieved: " + ", ".join(self.not_retrieved))
        return reasons


def retrieved_source_ids(tool_calls) -> set[str]:
    """Source IDs that `search_knowledge` calls actually returned."""
    found: set[str] = set()
    for call in tool_calls:
        if call["name"] != "search_knowledge" or call.get("is_error"):
            continue
        try:
            results = json.loads(call["result"]).get("results", [])
        except (ValueError, AttributeError):
            continue
        found.update(r["source_id"] for r in results if isinstance(r, dict) and "source_id" in r)
    return found


def score_citations(question: dict, answer: str, retrieved: set[str], known_sources) -> CitationScore:
    """Pass when every expected source is cited by its source ID and every reviewed source
    ID mentioned in the answer was actually retrieved during the run."""
    text = answer.casefold()
    cited = sorted(source for source in known_sources if source.casefold() in text)
    missing = [s for s in question.get("expected_sources") or [] if s not in cited]
    not_retrieved = [s for s in cited if s not in retrieved]
    return CitationScore(not (missing or not_retrieved), cited, missing, not_retrieved)
