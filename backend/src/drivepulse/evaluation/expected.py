"""Score an answer against expected values computed from the data.

A question may carry `expected_values`, a list of checks that must all hold:
    {"number": 24, "tolerance": 0}          a number within `tolerance` of the value (default: equal after rounding to the digits quoted)
    {"number": 9, "word": "nine"}           also accepts that whole word; opt in only for words that rarely appear otherwise
    {"text": "not flagged"}                  case-insensitive text
    {"any_of": ["no stored", "not found"]}  at least one of several texts
    {"ordered": ["B", "A", "E"]}            all appear, first mentions in this order
Each check may have a "label" shown in reports."""

import re
from dataclasses import dataclass, field
from decimal import Decimal

from drivepulse.evaluation.numbers import numbers_in


@dataclass
class ExpectedScore:
    passed: bool
    checked: int = 0
    missing: list[str] = field(default_factory=list)


def _label(check: dict) -> str:
    if "label" in check:
        return check["label"]
    for key in ("number", "text", "any_of", "ordered"):
        if key in check:
            return f"{key}: {check[key]}"
    return str(check)


def _has_number(answer: str, check: dict) -> bool:
    if "word" in check and re.search(rf"\b{re.escape(check['word'])}\b", answer, re.IGNORECASE):
        return True
    target = Decimal(str(check["number"]))
    tolerance = check.get("tolerance")
    for quoted in numbers_in(answer):
        value = quoted.value / 100 if quoted.percent and "percent" not in check else quoted.value
        if tolerance is not None:
            if abs(value - abs(target)) <= Decimal(str(tolerance)):
                return True
        else:
            digits = Decimal(1).scaleb(-quoted.decimals)
            if abs(value - abs(target)) <= digits / 2:
                return True
    return False


def _in_order(text: str, items: list[str]) -> bool:
    positions = [text.find(item.casefold()) for item in items]
    return all(p >= 0 for p in positions) and positions == sorted(positions)


def score_expected(question: dict, answer: str) -> ExpectedScore | None:
    """None when the question has no expected values."""
    checks = question.get("expected_values")
    if not checks:
        return None
    text = answer.casefold()
    missing = []
    for check in checks:
        if "number" in check:
            ok = _has_number(answer, check)
        elif "text" in check:
            ok = check["text"].casefold() in text
        elif "any_of" in check:
            ok = any(item.casefold() in text for item in check["any_of"])
        elif "ordered" in check:
            ok = _in_order(text, check["ordered"])
        else:
            raise ValueError(f"Unknown expected value check: {check}")
        if not ok:
            missing.append(_label(check))
    return ExpectedScore(not missing, len(checks), missing)
