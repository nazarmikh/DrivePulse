"""Check that numbers and dates in an answer are supported by the evidence the assistant received."""

import re
from bisect import bisect_left, bisect_right
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

# Integers up to this value are used freely in prose ("7-day", "top 5", "3 attempts").
SMALL_INTEGER = 31

DATE = re.compile(r"\b\d{4}-\d{2}-\d{2}\b")
# Hash-like tokens: at least eight hex characters including a letter, not part of a decimal.
HEX = re.compile(r"(?<![\w.])(?=[0-9]*[a-fA-F])[0-9a-fA-F]{8,}\b")
# Identifiers that mix letters and digits: MG07ACA14TA, smart_197_raw, toshiba-mg07-manual-r02, 4Kn, h1.
# Scientific notation such as 1e-8 is a number, not an identifier.
IDENTIFIER = re.compile(
    r"(?<![\w.])(?:[A-Za-z_][\w\-]*\d[\w\-]*|(?!\d+[eE][-+]?\d+\b)\d+[A-Za-z][\w\-]*)(?![\w])"
)
# Thousands separators only in groups of three, so "192, 193" or "3,4,5" are separate numbers.
NUMBER = re.compile(r"(?<![\w.])[-+]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?(?:[eE][-+]?\d+)?%?")
# In sources every digit run counts, including those inside identifiers such as smart_197_raw.
SOURCE_NUMBER = re.compile(r"(?<![\d.])\d+(?:\.\d+)?(?:[eE][-+]?\d+)?")


@dataclass
class Quoted:
    text: str
    value: Decimal
    decimals: int
    percent: bool


@dataclass
class NumberCheck:
    checked: int = 0
    unsupported: list[str] = field(default_factory=list)
    derived: list[str] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return not self.unsupported


def _normalise(text: str) -> str:
    return text.replace("−", "-").replace("–", "-")  # unicode minus and en dash


def _decimal(token: str) -> Decimal | None:
    try:
        return Decimal(token.replace(",", ""))
    except InvalidOperation:
        return None


def numbers_in(text: str) -> list[Quoted]:
    """Numbers in an answer, outside dates, hashes and identifiers."""
    text = HEX.sub(" ", _normalise(text))
    text = IDENTIFIER.sub(" ", DATE.sub(" ", text))
    found = []
    for match in NUMBER.finditer(text):
        raw = match.group(0)
        percent = raw.endswith("%")
        body = raw.rstrip("%").lstrip("+-")
        value = _decimal(body) if body else None
        if value is None:
            continue
        decimals = len(body.split(".")[1]) if "." in body and "e" not in body.lower() else 0
        found.append(Quoted(raw, value, decimals, percent))
    return found


def source_numbers(text: str) -> list[Decimal]:
    """Every number in a source text, including digits inside identifiers (SMART IDs, model numbers)."""
    text = HEX.sub(" ", DATE.sub(" ", _normalise(text)))
    values = (_decimal(token) for token in SOURCE_NUMBER.findall(text))
    return [value for value in values if value is not None]


def dates_in(text: str) -> list[str]:
    return DATE.findall(text)


def _round_to(value: Decimal, decimals: int) -> Decimal:
    return value.quantize(Decimal(1).scaleb(-decimals), rounding=ROUND_HALF_UP)


def _target(quoted: Quoted) -> tuple[Decimal, int]:
    """The value to look for in sources and how many decimals it was quoted to."""
    if quoted.percent:
        return quoted.value / 100, quoted.decimals + 2
    return quoted.value, quoted.decimals


def _matches(quoted: Quoted, source: Decimal) -> bool:
    """Equal, or equal after rounding both to the number of decimals quoted."""
    target, decimals = _target(quoted)
    source = abs(source)
    return source == target or _round_to(source, decimals) == _round_to(target, decimals)


def _close(quoted: Quoted, value: Decimal) -> bool:
    """A derived value may differ from the quoted one by one unit in the last quoted place."""
    target, decimals = _target(quoted)
    return abs(abs(value) - target) <= Decimal(1).scaleb(-decimals)


def _difference_of(quoted: Quoted, ordered: list[Decimal]) -> str | None:
    """The pair of source numbers that differ by the quoted amount (give or take one last digit)."""
    target, decimals = _target(quoted)
    tolerance = Decimal(1).scaleb(-decimals)
    for a in ordered:
        for centre in (a - target, a + target):  # b with a - b == target, or b - a == target
            for b in ordered[bisect_left(ordered, centre - tolerance) : bisect_right(ordered, centre + tolerance)]:
                if _close(quoted, a - b):
                    return f"{max(a, b).normalize():f} - {min(a, b).normalize():f}"
    return None


def _prefix_sums(text: str) -> list[Decimal]:
    """Running sums of the decimal numbers in one source, in order (for example the top-N contributions)."""
    values = [v for v in source_numbers(text) if v != v.to_integral_value()]
    sums, total = [], Decimal(0)
    for value in values[:60]:
        total += value
        sums.append(total)
    return sums


def check_numbers(answer: str, sources: list[str]) -> NumberCheck:
    """Compare the numbers and dates in `answer` with those in the source texts.

    A quoted number is supported when it equals (after rounding or percent conversion) a number
    in a source. It is derived when it equals the difference of two source numbers or a running
    sum of the decimals in one source, give or take one last digit; derived values are listed
    with the pair they match, because with many source numbers a coincidence is possible and a
    reader should confirm them. Dates are supported when they
    appear in a source and derived when they fall between two source dates (gaps and windows).
    Integers up to 31 are ignored."""
    source_text = "\n".join(sources)
    source_dates = set(dates_in(source_text))
    unique = sorted(set(source_numbers(source_text)))
    # Decimals are derived from decimals and integers from integers; mixing them (1 - 0.9904)
    # makes coincidental matches far too easy.
    whole = [v for v in unique if v == v.to_integral_value()]
    fractional = [v for v in unique if v != v.to_integral_value()]
    sums = sorted({total for source in sources for total in _prefix_sums(source)})
    result = NumberCheck()
    in_range = (min(source_dates), max(source_dates)) if source_dates else None

    for date in dict.fromkeys(dates_in(answer)):
        result.checked += 1
        if date in source_dates:
            continue
        # A date between two source dates is a statement about a gap or a window, not a new date.
        if in_range and in_range[0] <= date <= in_range[1]:
            result.derived.append(f"{date} (between source dates)")
        else:
            result.unsupported.append(date)

    for quoted in numbers_in(answer):
        if quoted.decimals == 0 and not quoted.percent and quoted.value <= SMALL_INTEGER:
            continue
        result.checked += 1
        if any(_matches(quoted, source) for source in unique):
            continue
        pair = _difference_of(quoted, fractional if quoted.decimals or quoted.percent else whole)
        if pair:
            result.derived.append(f"{quoted.text} (= {pair})")
        elif any(_close(quoted, total) for total in sums):
            result.derived.append(f"{quoted.text} (= a running sum)")
        else:
            result.unsupported.append(quoted.text)
    result.unsupported = list(dict.fromkeys(result.unsupported))
    result.derived = list(dict.fromkeys(result.derived))
    return result
