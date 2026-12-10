from decimal import Decimal

import pytest

from app.fees import calculate_fee, calculate_total


# The five cases from the brief.
@pytest.mark.parametrize(
    "amount, expected",
    [
        ("10.00", "2.00"),      # 3% = 0.30, below the minimum
        ("50.00", "2.00"),      # 3% = 1.50, below the minimum
        ("66.67", "2.00"),      # 3% = 2.0001, rounds to the minimum
        ("100.00", "3.00"),     # 3% exactly
        ("1000.00", "30.00"),   # top of the allowed range
    ],
)
def test_brief_examples(amount, expected):
    assert calculate_fee(Decimal(amount)) == Decimal(expected)


@pytest.mark.parametrize(
    "amount, expected",
    [
        ("66.66", "2.00"),    # just under the point where 3% reaches the minimum
        ("66.68", "2.00"),    # 3% = 2.0004, still rounds down to 2.00
        ("83.33", "2.50"),    # 2.4999 rounds up to 2.50 (a whole-dollar round() would give 2)
        ("75.00", "2.25"),    # cents must be kept; round(2.25) would give 2
        ("500.00", "15.00"),
        ("999.99", "30.00"),  # 29.9997
    ],
)
def test_cents_are_kept_and_minimum_applies(amount, expected):
    assert calculate_fee(Decimal(amount)) == Decimal(expected)


def test_halves_round_up_not_to_even():
    # 167.50 * 3% = 5.025 exactly. Half-up gives 5.03; banker's rounding or a
    # float that is slightly below 5.025 would give 5.02.
    assert calculate_fee(Decimal("167.50")) == Decimal("5.03")
    assert calculate_fee(167.50) == Decimal("5.03")


def test_result_always_has_two_decimal_places():
    assert str(calculate_fee(100)) == "3.00"
    assert str(calculate_fee("10")) == "2.00"


@pytest.mark.parametrize("amount", [100, 100.0, "100", "100.00", Decimal("100")])
def test_accepts_common_numeric_types(amount):
    assert calculate_fee(amount) == Decimal("3.00")


def test_float_input_is_not_distorted_by_binary_representation():
    assert calculate_fee(66.67) == Decimal("2.00")
    assert calculate_fee(0.1 + 0.2 + 99.7) == Decimal("3.00")  # 100.00000000000001 -> 3.00


@pytest.mark.parametrize(
    "bad", [0, -1, -50.5, "abc", "", None, True, False, [], {}, float("nan"), float("inf"), "NaN", "Infinity"]
)
def test_rejects_invalid_amounts(bad):
    with pytest.raises(ValueError):
        calculate_fee(bad)


def test_total_is_amount_plus_fee():
    assert calculate_total("100.00") == Decimal("103.00")
    assert calculate_total("50.00") == Decimal("52.00")
    assert calculate_total("1000.00") == Decimal("1030.00")
