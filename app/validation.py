"""Validation of the POST /transfers request body."""

import json
from decimal import Decimal

from .fees import CENT

MIN_AMOUNT = Decimal("10")
MAX_AMOUNT = Decimal("1000")
MAX_ID = 2**63 - 1  # largest BIGINT, so a huge id gives a 400 rather than a database error


class ValidationError(Exception):
    """Invalid client input. ``details`` lists every problem found."""

    def __init__(self, details):
        self.details = details if isinstance(details, list) else [details]
        super().__init__("; ".join(self.details))


def _reject_constant(name):
    raise ValueError(f"{name} is not allowed")


def _check_id(body: dict, key: str, errors: list):
    if key not in body or body[key] is None:
        errors.append(f"{key} is required")
        return None
    value = body[key]
    if isinstance(value, bool) or not isinstance(value, int) or not 0 < value <= MAX_ID:
        errors.append(f"{key} must be a positive whole number")
        return None
    return value


def _check_amount(body: dict, errors: list):
    if "amount" not in body or body["amount"] is None:
        errors.append("amount is required")
        return None
    value = body["amount"]
    if isinstance(value, bool) or not isinstance(value, (int, Decimal)):
        errors.append("amount must be a number")
        return None
    amount = Decimal(value)
    if not MIN_AMOUNT <= amount <= MAX_AMOUNT:
        errors.append(f"amount must be between {MIN_AMOUNT:.2f} and {MAX_AMOUNT:.2f} USD")
        return None
    if amount != amount.quantize(CENT):
        errors.append("amount must have at most 2 decimal places")
        return None
    return amount.quantize(CENT)


def parse_create_transfer(raw_body: bytes) -> dict:
    """Parse and validate a request body. Returns clean values or raises ValidationError."""
    try:
        # parse_float=Decimal keeps 66.67 exact instead of turning it into a binary float.
        body = json.loads(raw_body or b"", parse_float=Decimal, parse_constant=_reject_constant)
    except (ValueError, UnicodeDecodeError):
        raise ValidationError("request body must be valid JSON") from None
    if not isinstance(body, dict):
        raise ValidationError("request body must be a JSON object")

    errors = []
    customer_id = _check_id(body, "customerId", errors)
    recipient_id = _check_id(body, "recipientId", errors)
    amount = _check_amount(body, errors)
    if errors:
        raise ValidationError(errors)
    return {"customer_id": customer_id, "recipient_id": recipient_id, "amount": amount}
