"""The mutation harness, on small controlled evidence where the expected outcome is known."""

from drivepulse.evaluation.mutation import (
    Mutation,
    accepted_numbers,
    mutations,
    report,
    run_mutations,
)
from drivepulse.evaluation.numbers import check_numbers

EVIDENCE = [
    '{"date":"2026-05-15","uncalibrated_score":0.99619,"threshold":0.9745427,"shap_value":-2.7812,'
    '"serial_count":4242,"window":"2026-04-16 to 2026-05-15"}'
]
ANSWER = (
    "On 2026-05-15 the score was 0.9962 against a threshold of 0.9745, and SMART contributed -2.78. "
    "The record holds 4242 rows."
)


def outcomes_for(answer=ANSWER, sources=EVIDENCE):
    return run_mutations(answer, sources)


def by_kind(outcomes):
    grouped = {}
    for outcome in outcomes:
        grouped.setdefault(outcome.mutation.kind, []).append(outcome)
    return grouped


def test_every_accepted_number_gets_a_mutation_of_each_kind():
    kinds = by_kind(outcomes_for())
    assert set(kinds) == {"digit", "scale", "sign", "date", "swap"}
    assert {o.mutation.original for o in kinds["digit"]} == {"0.9962", "0.9745", "-2.78", "4242"}


def test_a_baseline_answer_is_accepted_so_mutations_are_meaningful():
    check = check_numbers(ANSWER, EVIDENCE)
    assert check.passed
    assert accepted_numbers(ANSWER, EVIDENCE, check) >= {"0.9962", "0.9745", "-2.78", "4242"}


def test_corrupted_digits_scales_signs_and_dates_are_caught_on_small_evidence():
    kinds = by_kind(outcomes_for())
    for kind in ("digit", "scale", "sign", "date"):
        missed = [(o.mutation.original, o.mutation.replacement) for o in kinds[kind] if not o.caught]
        assert not missed, (kind, missed)


def test_swapping_two_valid_numbers_is_not_detected_by_design():
    swaps = by_kind(outcomes_for())["swap"]
    assert swaps and not any(o.caught for o in swaps)  # each value still appears somewhere in the evidence


def test_plain_small_integers_and_identifiers_are_not_mutated():
    answer = "Top 5 of 20 features for drive 8c5ded2a3ae812ec0c668cd87f92f80fc64dccd8f07cf705cbdc42121e4cf2a9 on MG07ACA14TA."
    assert mutations(answer, {"5", "20"}, set()) == []


def test_dates_outside_the_evidence_are_left_alone_and_evidence_dates_are_shifted():
    found = [m for m in mutations("It was 2026-05-15.", set(), {"2026-05-15"}) if m.kind == "date"]
    assert len(found) == 1 and found[0].replacement not in {"2026-05-15"}
    assert mutations("It was 2026-05-15.", set(), set()) == []


def test_a_mutation_explained_away_as_derived_is_reported_as_missed():
    sources = ['{"a":0.9962,"b":0.0031,"c":0.9931}']  # 0.9931 = 0.9962 - 0.0031
    answer = "The first value is 0.9962 and the third is 0.9931."
    digit = [o for o in run_mutations(answer, sources) if o.mutation.kind == "digit"]
    assert any(o.how == "derived" and not o.caught for o in digit)  # 0.9932 is within a digit of 0.9962 - 0.0031


def test_report_gives_rates_per_kind_and_lists_misses():
    text = report(run_mutations(ANSWER, EVIDENCE))
    assert "digit" in text and "swap" in text and "100%" in text and "0%" in text
    assert "Missed swap mutations" in text


def test_mutation_dataclass_carries_the_changed_answer():
    mutation = Mutation("sign", "2.78", "-2.78", "x -2.78")
    assert mutation.answer == "x -2.78"
