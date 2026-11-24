from drivepulse.evaluation.expected import score_expected


def score(checks, answer):
    return score_expected({"expected_values": checks}, answer)


def test_questions_without_expected_values_are_not_scored():
    assert score_expected({"id": "q"}, "anything") is None
    assert score_expected({"expected_values": []}, "anything") is None


def test_a_number_must_match_at_the_digits_quoted():
    check = [{"number": 0.0058}]
    assert score(check, "The difference is 0.0058.").passed
    assert score(check, "Roughly 0.006 apart.").passed  # rounded form of the same value
    assert not score(check, "The difference is 0.009.").passed
    assert not score(check, "No numbers here.").passed


def test_integer_targets_need_the_exact_integer():
    assert score([{"number": 24}], "Drive A had 24 such days.").passed
    assert not score([{"number": 24}], "Drive A had 25 such days.").passed
    assert score([{"number": 735}], "That is 735 more.").passed
    assert score([{"number": 1234}], "About 1,234 rows.").passed


def test_an_explicit_tolerance_replaces_the_rounding_rule():
    assert score([{"number": 0.0225, "tolerance": 0.0006}], "The margin is 0.0224.").passed
    assert not score([{"number": 0.0225, "tolerance": 0.00005}], "The margin is 0.0224.").passed


def test_text_any_of_and_ordered_checks():
    assert score([{"text": "Not Flagged"}], "The drive is not flagged.").passed
    assert score([{"any_of": ["no stored", "not found"]}], "Result: not found.").passed
    assert not score([{"any_of": ["no stored", "not found"]}], "Result: 0.9.").passed
    ranking = [{"ordered": ["07e6421a", "8c5ded2a", "74f6f182"]}]
    assert score(ranking, "1. 07e6421a 2. 8c5ded2a 3. 74f6f182").passed
    assert not score(ranking, "1. 8c5ded2a 2. 07e6421a 3. 74f6f182").passed
    assert not score(ranking, "07e6421a then 8c5ded2a only").passed


def test_all_checks_must_pass_and_missing_ones_are_labelled():
    result = score([{"number": 6, "label": "peak value"}, {"text": "SMART 197"}], "SMART 197 peaked at 5.")
    assert not result.passed and result.checked == 2 and result.missing == ["peak value"]


def test_an_unknown_check_is_an_error():
    import pytest

    with pytest.raises(ValueError):
        score([{"nope": 1}], "x")


def test_a_spelled_out_number_counts_only_when_the_check_opts_in():
    spelled = [{"number": 9, "word": "nine"}]
    assert score(spelled, "Nine of the inputs use it.").passed
    assert score(spelled, "There are 9 of them.").passed
    assert not score(spelled, "There are ten of them.").passed
    assert not score(spelled, "Nineteen of them.").passed  # a whole word, not a prefix
    assert not score([{"number": 9}], "Nine of the inputs use it.").passed  # off by default
