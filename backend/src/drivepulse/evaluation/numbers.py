"""Check that numbers and dates in an answer are supported by the evidence the assistant received.

A heuristic review aid, not a fact checker: it finds values that appear nowhere in the evidence, and
lists values that could be computed from it so that a reader can confirm them."""

import re
from bisect import bisect_left, bisect_right
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

# Plain integers up to this value are used freely in prose ("7-day", "top 5", "3 attempts").
SMALL_INTEGER = 31
# Only precise decimals (scores, thresholds, SHAP values) can be operands of a derived value, and only
# values quoted with at least this many decimals can be explained as derived. With many numbers in the
# evidence, some pair of integers or short decimals gives almost any value, so looser rules let corrupted
# answers pass as "computed".
DERIVED_OPERAND_DECIMALS = 3
DERIVED_QUOTED_DECIMALS = 2

DATE = re.compile(r"\b\d{4}-\d{2}-\d{2}\b")
# Hash-like tokens: at least eight hex characters including a letter, not part of a decimal.
HEX = re.compile(r"(?<![\w.])(?=[0-9]*[a-fA-F])[0-9a-fA-F]{8,}\b")
# Identifiers that mix letters and digits: MG07ACA14TA, smart_197_raw, toshiba-mg07-manual-r02, 4Kn, h1.
# Scientific notation with a signed exponent or a decimal mantissa (1e-8, 1.5e3) is a number; a bare
# digits-e-digits token such as an abbreviated ID (07e6) is not.
IDENTIFIER = re.compile(
    r"(?<![\w.])(?:[A-Za-z_][\w\-]*\d[\w\-]*|(?!\d+[eE][-+]\d+\b)\d+[A-Za-z][\w\-]*)(?![\w])"
)
# Thousands separators only in groups of three, so "192, 193" or "3,4,5" are separate numbers.
NUMBER = re.compile(r"(?<![\w.])[-+]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+(?:[eE][-+]?\d+)?|[eE][-+]\d+)?%?")
# In sources every digit run counts, including those inside identifiers such as smart_197_raw.
# A leading minus counts as a sign only when it does not follow a letter or digit (smart-197, 10-14).
SOURCE_NUMBER = re.compile(r"(?<![\d.])(?P<sign>(?<![\w])-)?(?P<number>\d+(?:\.\d+(?:[eE][-+]?\d+)?|[eE][-+]\d+)?)")


@dataclass
class Quoted:
    text: str
    value: Decimal  # magnitude
    decimals: int
    percent: bool
    sign: int | None  # +1 or -1 when the answer wrote an explicit sign, otherwise None
    scientific: bool = False


@dataclass
class NumberCheck:
    checked: int = 0
    unsupported: list[str] = field(default_factory=list)
    derived: list[str] = field(default_factory=list)
    review: list[str] = field(default_factory=list)  # dates inside the evidence window but not in it

    @property
    def passed(self) -> bool:
        return not (self.unsupported or self.review)


def _normalise(text: str) -> str:
    return text.replace("−", "-").replace("–", "-")  # unicode minus and en dash


def _decimal(token: str) -> Decimal | None:
    try:
        return Decimal(token.replace(",", ""))
    except InvalidOperation:
        return None


def _decimals_of(value: Decimal) -> int:
    """Decimal places of the written value; 9e-8 has eight, so it is compared at that precision."""
    return max(0, -value.as_tuple().exponent)


def numbers_in(text: str) -> list[Quoted]:
    """Numbers in an answer, outside dates, hashes and identifiers."""
    text = HEX.sub(" ", _normalise(text))
    text = IDENTIFIER.sub(" ", DATE.sub(" ", text))
    found = []
    for match in NUMBER.finditer(text):
        raw = match.group(0)
        percent = raw.endswith("%")
        sign = {"+": 1, "-": -1}.get(raw[0])
        body = raw.rstrip("%").lstrip("+-")
        value = _decimal(body) if body else None
        if value is None:
            continue
        scientific = "e" in body.lower()
        decimals = _decimals_of(value) if scientific else (len(body.split(".")[1]) if "." in body else 0)
        found.append(Quoted(raw, value, decimals, percent, sign, scientific))
    return found


def source_numbers(text: str) -> list[Decimal]:
    """Every number in a source text with its sign, including digits inside identifiers (SMART IDs)."""
    text = HEX.sub(" ", DATE.sub(" ", _normalise(text)))
    values = []
    for match in SOURCE_NUMBER.finditer(text):
        value = _decimal(match.group("number"))
        if value is not None:
            values.append(-value if match.group("sign") else value)
    return values


def dates_in(text: str) -> list[str]:
    return DATE.findall(text)


def _round_to(value: Decimal, decimals: int) -> Decimal:
    return value.quantize(Decimal(1).scaleb(-decimals), rounding=ROUND_HALF_UP)


def _target(quoted: Quoted) -> tuple[Decimal, int]:
    """The magnitude to look for in sources and how many decimals it was quoted to."""
    if quoted.percent:
        return quoted.value / 100, quoted.decimals + 2
    return quoted.value, quoted.decimals


def _sign_ok(quoted: Quoted, value: Decimal) -> bool:
    """An unsigned quotation matches either sign; an explicit sign must match the evidence's sign."""
    return quoted.sign is None or value == 0 or (value > 0) == (quoted.sign > 0)


def _matches(quoted: Quoted, source: Decimal) -> bool:
    """Equal, or equal after rounding both to the number of decimals quoted, with a matching sign."""
    if not _sign_ok(quoted, source):
        return False
    target, decimals = _target(quoted)
    source = abs(source)
    return source == target or _round_to(source, decimals) == _round_to(target, decimals)


def _close(quoted: Quoted, value: Decimal) -> bool:
    """A derived value may differ from the quoted one by one unit in the last quoted place."""
    if not _sign_ok(quoted, value):
        return False
    target, decimals = _target(quoted)
    return abs(abs(value) - target) <= Decimal(1).scaleb(-decimals)


def _difference_of(quoted: Quoted, ordered: list[Decimal]) -> str | None:
    """The pair of source numbers whose difference is the quoted amount (give or take one last digit)."""
    target, decimals = _target(quoted)
    tolerance = Decimal(1).scaleb(-decimals)
    for a in ordered:
        for centre in {a - target, a + target}:  # b with a - b equal to the amount in either direction
            for b in ordered[bisect_left(ordered, centre - tolerance) : bisect_right(ordered, centre + tolerance)]:
                if _close(quoted, a - b):
                    high, low = max(a, b), min(a, b)
                    return f"{high.normalize():f} - {low.normalize():f}"
    return None


def _prefix_sums(text: str) -> list[Decimal]:
    """Running signed sums of the decimal numbers in one source, in order (for example top-N contributions)."""
    values = [v for v in source_numbers(text) if _decimals_of(v) >= DERIVED_OPERAND_DECIMALS]
    sums, total = [], Decimal(0)
    for value in values[:60]:
        total += value
        sums.append(total)
    return sums


def check_numbers(answer: str, sources: list[str]) -> NumberCheck:
    """Compare the numbers and dates in `answer` with those in the source texts.

    A quoted number is supported when it equals (after rounding or percent conversion) a number in a
    source with the same sign; an unsigned quotation matches either sign. It is derived when it equals
    the difference of two precise source decimals or a running sum of the precise decimals in one source,
    give or take one last digit, and only when the quoted value has at least two decimals (or is a
    percent); integers are never derived. Derived values are listed with the pair they match, because
    a coincidence is still possible and a reader should confirm them. Plain integers up to 31 are
    ignored. A date is supported only when it appears in a source; a date that merely falls inside the
    source dates is listed for review, since a window is not proof that something happened on a day."""
    source_text = "\n".join(sources)
    source_dates = set(dates_in(source_text))
    signed = sorted(set(source_numbers(source_text)))
    precise = [v for v in signed if _decimals_of(v) >= DERIVED_OPERAND_DECIMALS]
    sums = sorted({total for source in sources for total in _prefix_sums(source)})
    result = NumberCheck()
    in_range = (min(source_dates), max(source_dates)) if source_dates else None

    for date in dict.fromkeys(dates_in(answer)):
        result.checked += 1
        if date in source_dates:
            continue
        if in_range and in_range[0] <= date <= in_range[1]:
            result.review.append(f"{date} (inside the evidence window, not in the evidence)")
        else:
            result.unsupported.append(date)

    for quoted in numbers_in(answer):
        plain_integer = quoted.decimals == 0 and not quoted.percent and not quoted.scientific
        if plain_integer and quoted.value <= SMALL_INTEGER:
            continue
        result.checked += 1
        if any(_matches(quoted, source) for source in signed):
            continue
        explainable = quoted.percent or quoted.decimals >= DERIVED_QUOTED_DECIMALS
        pair = _difference_of(quoted, precise) if explainable else None
        if pair:
            result.derived.append(f"{quoted.text} (= {pair})")
        elif explainable and any(_close(quoted, total) for total in sums):
            result.derived.append(f"{quoted.text} (= a running sum)")
        else:
            result.unsupported.append(quoted.text)
    result.unsupported = list(dict.fromkeys(result.unsupported))
    result.derived = list(dict.fromkeys(result.derived))
    return result
