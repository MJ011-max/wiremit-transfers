"""HTTP endpoints for the transfers service."""

import logging
from datetime import datetime, timezone
from decimal import Decimal

from flask import Blueprint, abort, current_app, g, jsonify, request
from werkzeug.exceptions import HTTPException

from . import repository as repo
from .fees import CENT, calculate_fee
from .validation import MAX_ID, ValidationError, parse_create_transfer

bp = Blueprint("api", __name__)
log = logging.getLogger(__name__)


# ---- database connection: one per request, always closed afterwards ----------

def get_conn():
    if "conn" not in g:
        g.conn = current_app.config["DATABASE"].connect()
    return g.conn


@bp.teardown_app_request
def close_conn(_exc):
    conn = g.pop("conn", None)
    if conn is not None:
        conn.close()


# ---- JSON output ---------------------------------------------------------------

def _money(value) -> str:
    # Money is returned as a string ("103.00") so no client rounds it as a float.
    return str(Decimal(str(value)).quantize(CENT))


def _timestamp(value) -> str:
    if isinstance(value, datetime):
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
    return str(value)  # SQLite already stores ISO-8601 UTC text


def serialize(row: dict) -> dict:
    return {
        "id": row["id"],
        "customerId": row["customer_id"],
        "recipientId": row["recipient_id"],
        "amount": _money(row["amount"]),
        "fee": _money(row["fee"]),
        "total": _money(row["total"]),
        "status": row["status"],
        "currency": row.get("currency", "USD"),
        "destinationCountry": row.get("destination_country", "Zimbabwe"),
        "createdAt": _timestamp(row["created_at"]),
    }


# ---- errors: always JSON, never an HTML page or a stack trace ------------------

@bp.app_errorhandler(ValidationError)
def handle_validation_error(err):
    return jsonify(error=str(err), details=err.details), 400


@bp.app_errorhandler(HTTPException)
def handle_http_error(err):
    return jsonify(error=err.description), err.code


@bp.app_errorhandler(Exception)
def handle_unexpected_error(err):
    log.exception("unhandled error")
    return jsonify(error="internal server error"), 500


def _require_valid_id(value: int, what: str):
    if value > MAX_ID:  # cannot exist, and would overflow a BIGINT column
        abort(404, description=f"{what} {value} not found")


# ---- endpoints -------------------------------------------------------------------

@bp.get("/health")
def health():
    try:
        get_conn().query_one("SELECT 1 AS ok")
    except Exception:
        log.exception("health check failed: database unreachable")
        return jsonify(status="error", detail="database unavailable"), 503
    return jsonify(status="ok")


@bp.post("/transfers")
def create_transfer():
    data = parse_create_transfer(request.get_data())
    customer_id, recipient_id = data["customer_id"], data["recipient_id"]
    conn = get_conn()

    if not repo.customer_exists(conn, customer_id):
        raise ValidationError(f"customer {customer_id} does not exist")
    recipient = repo.get_recipient(conn, recipient_id)
    if recipient is None:
        raise ValidationError(f"recipient {recipient_id} does not exist")
    if recipient["customer_id"] != customer_id:
        raise ValidationError(
            f"recipient {recipient_id} does not belong to customer {customer_id}"
        )

    amount = data["amount"]
    fee = calculate_fee(amount)
    recipient_currency = recipient.get("currency")
    recipient_country = recipient.get("country")
    currency = recipient_currency or data["currency"]
    destination_country = recipient_country or data["destination_country"]
    row = repo.insert_transfer(
        conn, customer_id, recipient_id, amount, fee, amount + fee,
        currency, destination_country,
    )

    response = jsonify(serialize(row))
    response.status_code = 201
    response.headers["Location"] = f"/transfers/{row['id']}"
    return response


@bp.get("/transfers/<int:transfer_id>")
def get_transfer(transfer_id):
    _require_valid_id(transfer_id, "transfer")
    row = repo.get_transfer(get_conn(), transfer_id)
    if row is None:
        abort(404, description=f"transfer {transfer_id} not found")
    return jsonify(serialize(row))


@bp.patch("/transfers/<int:transfer_id>/cancel")
def cancel_transfer(transfer_id):
    _require_valid_id(transfer_id, "transfer")
    conn = get_conn()
    row = repo.cancel_pending_transfer(conn, transfer_id)
    if row is None:
        existing = repo.get_transfer(conn, transfer_id)
        if existing is None:
            abort(404, description=f"transfer {transfer_id} not found")
        abort(
            409,
            description=(
                f"only PENDING transfers can be cancelled; "
                f"transfer {transfer_id} is {existing['status']}"
            ),
        )
    return jsonify(serialize(row))


@bp.get("/customers/<int:customer_id>/transfers")
def list_customer_transfers(customer_id):
    status = request.args.get("status")
    if status is not None:
        status = status.strip().upper()
        if status not in repo.VALID_STATUSES:
            raise ValidationError(
                "status must be one of " + ", ".join(repo.VALID_STATUSES)
            )

    _require_valid_id(customer_id, "customer")
    conn = get_conn()
    if not repo.customer_exists(conn, customer_id):
        abort(404, description=f"customer {customer_id} not found")
    rows = repo.list_customer_transfers(conn, customer_id, status)
    return jsonify([serialize(row) for row in rows])
