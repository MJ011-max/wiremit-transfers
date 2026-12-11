"""Browser UI for signup, recipients and transfers."""

import re
import secrets
from decimal import Decimal, InvalidOperation

from flask import Blueprint, flash, get_flashed_messages, g, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from .api import get_conn
from .fees import calculate_fee

web_bp = Blueprint("web", __name__)
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
COUNTRIES = ("Zimbabwe", "South Africa", "United Kingdom", "United States", "European Union")
CURRENCIES = ("USD", "ZAR", "GBP", "EUR", "ZWL")


def _csrf_token():
    token = session.get("csrf_token")
    if not token:
        token = secrets.token_hex(32)
        session["csrf_token"] = token
    return token


def _check_csrf():
    if request.form.get("csrf_token") != _csrf_token():
        flash("Your session expired. Please try again.", "error")
        return False
    return True


def _customer_id():
    return session.get("customer_id")


@web_bp.app_context_processor
def ui_context():
    return {"csrf_token": _csrf_token, "flashes": get_flashed_messages(with_categories=True)}


@web_bp.route("/", methods=["GET"])
def home():
    customer_id = _customer_id()
    if not customer_id:
        return redirect(url_for("web.login"))
    conn = get_conn()
    customer = conn.query_one("SELECT id, full_name, email FROM customers WHERE id = ?", (customer_id,))
    if not customer:
        session.clear()
        return redirect(url_for("web.login"))
    recipients = conn.query(
        "SELECT id, full_name, bank_name, account_number, country, currency FROM recipients "
        "WHERE customer_id = ? ORDER BY id", (customer_id,)
    )
    transfers = conn.query(
        "SELECT id, recipient_id, amount, fee, total, status, currency, destination_country, created_at "
        "FROM transfers WHERE customer_id = ? "
        "ORDER BY created_at DESC, id DESC", (customer_id,)
    )
    return render_template(
        "dashboard.html",
        customer=customer,
        recipients=recipients,
        transfers=transfers,
        countries=COUNTRIES,
        currencies=CURRENCIES,
    )


@web_bp.route("/signup", methods=["GET", "POST"])
def signup():
    if _customer_id():
        return redirect(url_for("web.home"))
    if request.method == "POST":
        if not _check_csrf():
            return redirect(url_for("web.signup"))
        full_name = request.form.get("full_name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        confirm = request.form.get("confirm_password", "")
        if len(full_name) < 2:
            flash("Enter your full name.", "error")
        elif not EMAIL_RE.match(email):
            flash("Enter a valid email address.", "error")
        elif len(password) < 8:
            flash("Password must be at least 8 characters.", "error")
        elif password != confirm:
            flash("Passwords do not match.", "error")
        else:
            conn = get_conn()
            existing = conn.query_one("SELECT id FROM customers WHERE email = ?", (email,))
            if existing:
                flash("An account with that email already exists.", "error")
            else:
                row = conn.query_one(
                    "INSERT INTO customers (full_name, email, password_hash) "
                    "VALUES (?, ?, ?) RETURNING id, full_name, email",
                    (full_name, email, generate_password_hash(password)),
                )
                conn.commit()
                session.clear()
                session["customer_id"] = row["id"]
                return redirect(url_for("web.home"))
    return render_template("signup.html")


@web_bp.route("/login", methods=["GET", "POST"])
def login():
    if _customer_id():
        return redirect(url_for("web.home"))
    if request.method == "POST":
        if not _check_csrf():
            return redirect(url_for("web.login"))
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        conn = get_conn()
        customer = conn.query_one(
            "SELECT id, password_hash FROM customers WHERE email = ?", (email,)
        )
        if not customer or not customer["password_hash"] or not check_password_hash(customer["password_hash"], password):
            flash("Invalid email or password.", "error")
        else:
            session.clear()
            session["customer_id"] = customer["id"]
            return redirect(url_for("web.home"))
    return render_template("login.html")


@web_bp.post("/logout")
def logout():
    if not _check_csrf():
        return redirect(url_for("web.home"))
    session.clear()
    return redirect(url_for("web.login"))


@web_bp.post("/recipients")
def add_recipient():
    customer_id = _customer_id()
    if not customer_id:
        return redirect(url_for("web.login"))
    if not _check_csrf():
        return redirect(url_for("web.home"))
    name = request.form.get("name", "").strip()
    bank = request.form.get("bank", "").strip()
    account = request.form.get("account", "").strip()
    country = request.form.get("country", "Zimbabwe").strip()
    currency = request.form.get("currency", "USD").strip().upper()
    if not name or not bank or not account:
        flash("Name, bank and account number are required.", "error")
        return redirect(url_for("web.home"))
    if country not in COUNTRIES or currency not in CURRENCIES:
        flash("Choose a supported country and currency.", "error")
        return redirect(url_for("web.home"))
    conn = get_conn()
    try:
        conn.query(
            "INSERT INTO recipients "
            "(customer_id, full_name, bank_name, account_number, country, currency) "
            "VALUES (?, ?, ?, ?, ?, ?) ",
            (customer_id, name, bank, account, country, currency),
        )
        conn.commit()
        flash("Recipient saved.", "success")
    except Exception:
        conn.rollback()
        flash("That recipient account is already saved or the details are invalid.", "error")
    return redirect(url_for("web.home"))


@web_bp.post("/payments")
def make_payment():
    customer_id = _customer_id()
    if not customer_id:
        return redirect(url_for("web.login"))
    if not _check_csrf():
        return redirect(url_for("web.home"))
    try:
        recipient_id = int(request.form.get("recipient_id", ""))
        amount = Decimal(request.form["amount"])
        if amount != amount.quantize(Decimal("0.01")):
            flash("Amount must have at most 2 decimal places.", "error")
            return redirect(url_for("web.home"))
        amount = amount.quantize(Decimal("0.01"))
    except (ValueError, KeyError, InvalidOperation):
        flash("Enter a valid recipient and amount.", "error")
        return redirect(url_for("web.home"))
    if amount < Decimal("10") or amount > Decimal("1000"):
        flash("Amount must be between USD 10.00 and USD 1,000.00.", "error")
        return redirect(url_for("web.home"))
    conn = get_conn()
    recipient = conn.query_one(
        "SELECT id, country, currency FROM recipients WHERE id = ? AND customer_id = ?",
        (recipient_id, customer_id),
    )
    if not recipient:
        flash("Choose a recipient saved to your account.", "error")
        return redirect(url_for("web.home"))
    fee = calculate_fee(amount)
    total = amount + fee
    row = conn.query_one(
        "INSERT INTO transfers "
        "(customer_id, recipient_id, amount, fee, total, status, currency, destination_country) "
        "VALUES (?, ?, ?, ?, ?, 'PENDING', ?, ?) RETURNING id",
        (customer_id, recipient_id, amount, fee, total, recipient["currency"], recipient["country"]),
    )
    conn.commit()
    flash(
        f"Payment created: {recipient['currency']} {total:.2f} "
        f"to {recipient['country']} (including {recipient['currency']} {fee:.2f} fee).",
        "success",
    )
    return redirect(url_for("web.home"))


@web_bp.post("/payments/<int:transfer_id>/cancel")
def cancel_payment(transfer_id):
    customer_id = _customer_id()
    if not customer_id:
        return redirect(url_for("web.login"))
    if not _check_csrf():
        return redirect(url_for("web.home"))
    conn = get_conn()
    row = conn.query_one(
        "UPDATE transfers SET status = 'CANCELLED' "
        "WHERE id = ? AND customer_id = ? AND status = 'PENDING' "
        "RETURNING id",
        (transfer_id, customer_id),
    )
    if row:
        conn.commit()
        flash("Payment cancelled.", "success")
    else:
        conn.rollback()
        flash("This payment is no longer pending.", "error")
    return redirect(url_for("web.home"))
