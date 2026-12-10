"""Fee calculation for Wiremit transfers.

Rule: the fee is 3% of the amount, with a minimum of USD 2.00, rounded to the
nearest cent (halves round up). The customer pays amount + fee.

What was wrong with the original function
-----------------------------------------
1. ``amount * 0.3`` is 30%, not 3%.
2. ``fee == 2`` is a comparison, not an assignment, so the minimum fee was never
   applied.
3. ``round(fee)`` rounds to a whole dollar, so 2.50 would become 2 (and Python's
   round() uses banker's rounding). Fees are in dollars *and cents*.
4. Binary floats cannot represent most decimal amounts exactly (0.03 * 167.50
   is not exactly 5.025), which makes cent rounding unreliable for money.
   ``Decimal`` is used instead.
"""

from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

FEE_RATE = Decimal("0.03")
MIN_FEE = Decimal("2.00")
CENT = Decimal("0.01")


def to_decimal(value) -> Decimal:
    """Convert a number-like value to a finite Decimal, or raise ValueError."""
    if isinstance(value, bool):  # bool is a subclass of int; True is not an amount
        raise ValueError("amount must be a number")
    if isinstance(value, Decimal):
        result = value
    elif isinstance(value, (int, str)):
        try:
            result = Decimal(value)
        except InvalidOperation:
            raise ValueError("amount must be a number") from None
    elif isinstance(value, float):
        # str() gives the shortest repr (e.g. '66.67'), avoiding binary noise.
        result = Decimal(str(value))
    else:
        raise ValueError("amount must be a number")
    if not result.is_finite():
        raise ValueError("amount must be a finite number")
    return result


def calculate_fee(amount) -> Decimal:
    """Return the fee for ``amount`` in USD, rounded to cents.

    Raises ValueError if the amount is not a positive, finite number.
    Whether the amount is inside the allowed transfer range (10 to 1,000) is
    checked separately, in ``app.validation``.
    """
    value = to_decimal(amount)
    if value <= 0:
        raise ValueError("amount must be greater than zero")
    fee = max(value * FEE_RATE, MIN_FEE)
    return fee.quantize(CENT, rounding=ROUND_HALF_UP)


def calculate_total(amount) -> Decimal:
    """Return what the customer pays: the amount plus the fee."""
    value = to_decimal(amount).quantize(CENT, rounding=ROUND_HALF_UP)
    return value + calculate_fee(value)
