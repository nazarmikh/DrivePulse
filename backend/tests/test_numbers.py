from decimal import Decimal

from drivepulse.evaluation.numbers import check_numbers, dates_in, numbers_in

TOOL = (
    '{"found":true,"date":"2026-05-15","uncalibrated_score":0.99619,"threshold":0.9745427188595972,'
    '"features":[{"feature":"smart_197_raw","shap_value":2.7812,"feature_value":1.0},'
    '{"feature":"smart_196_raw","shap_value":-1.0231}],"baseline":-1.93,"count":79,"serial":"40M0A0AKF97G"}'
)


def values(text):
    return [q.value for q in numbers_in(text)]


def test_numbers_ignore_identifiers_dates_and_hashes():
    text = (
        "Drive 8c5ded2a3ae812ec0c668cd87f92f80fc64dccd8f07cf705cbdc42121e4cf2a9 (MG07ACA14TA) is in "
        "toshiba-mg07-manual-r02 on 2026-05-15, field smart_197_raw, version cutoff_correct_h1_20261001_v1."
    )
    assert values(text) == []
    assert dates_in(text) == ["2026-05-15"]


def test_numbers_parse_signs_commas_percent_and_decimals():
    found = {q.text: q for q in numbers_in("margin −1.93, 8,040 rows, 99.6% chance, +2.78, 1e-8")}
    assert found["-1.93"].value == Decimal("1.93") and found["-1.93"].decimals == 2
    assert found["8,040"].value == Decimal("8040")
    assert found["99.6%"].percent and found["99.6%"].decimals == 1
    assert found["+2.78"].value == Decimal("2.78")
    assert found["1e-8"].value == Decimal("1E-8")


def test_correctly_quoted_and_rounded_values_are_supported():
    answer = (
        "On 2026-05-15 the score was 0.9962, above the 0.9745 threshold. SMART 197 contributed +2.78 and "
        "SMART 196 −1.02, from a baseline of −1.93. The model has 79 features."
    )
    check = check_numbers(answer, [TOOL])
    assert check.passed and not check.derived, (check.unsupported, check.derived)


def test_a_fabricated_number_or_date_is_caught():
    answer = "The score was 0.9871 on 2026-05-14, with 91 features."
    check = check_numbers(answer, [TOOL])
    assert check.unsupported == ["2026-05-14", "0.9871", "91"]
    assert not check.passed


def test_values_from_the_question_and_arguments_are_supported():
    check = check_numbers("No, 99.6% is not a probability; the score was 0.996.", ["Drive scored 0.996, so 99.6% chance?"])
    assert check.passed


def test_percent_form_of_a_stored_value_is_supported():
    assert check_numbers("That is 99.6%.", ['{"score":0.99619}']).passed
    assert not check_numbers("That is 98.6%.", ['{"score":0.99619}']).passed


def test_a_difference_of_two_supported_values_is_derived_not_unsupported():
    check = check_numbers("It is about 0.00024 below the threshold.", ['{"score":0.9743,"threshold":0.97454}'])
    assert check.passed and len(check.derived) == 1
    assert check.derived[0].startswith("0.00024 (= 0.97454 - 0.9743)")


def test_small_integers_are_ignored_but_larger_integers_are_checked():
    check = check_numbers("Seven-day horizon, 7 days, top 5 of 79 features, 2 batches, 5000 rows.", [TOOL])
    assert check.unsupported == ["5000"]


def test_each_value_is_reported_once():
    check = check_numbers("It scored 0.123 and again 0.123.", [TOOL])
    assert check.unsupported == ["0.123"] and check.checked == 2


def test_large_source_sets_are_checked_quickly():
    rows = ",".join(f'{{"raw":{i},"x":{i * 0.37:.2f}}}' for i in range(3000))
    check = check_numbers("The value 12345.678 appears nowhere.", [rows])
    assert check.unsupported == ["12345.678"]


def test_lists_of_numbers_are_not_read_as_thousands():
    assert values("SMART IDs 3, 4, 5, 9, 192, 193 and 8,040 rows") == [
        Decimal(v) for v in ("3", "4", "5", "9", "192", "193", "8040")
    ]
    assert check_numbers("IDs 192, 193, 194.", ['{"ids":[192,193,194]}']).passed
