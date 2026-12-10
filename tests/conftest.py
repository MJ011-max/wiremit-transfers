"""Shared test fixtures.

By default the tests run against a throw-away SQLite file, so they need no
setup. To run them against PostgreSQL instead (as CI does), set
TEST_DATABASE_URL to an *empty, disposable* database, e.g.

    TEST_DATABASE_URL=postgresql://postgres:postgres@localhost:5432/transfers_test pytest

WARNING: in that mode the `public` schema is dropped and recreated for every test.
"""

import os
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

import pytest

from app import create_app
from app.db import Database
from app.fees import calculate_fee

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture
def database(tmp_path):
    url = os.environ.get("TEST_DATABASE_URL") or f"sqlite:///{tmp_path / 'test.db'}"
    db = Database(url)
    if db.is_sqlite:
        db.init_sqlite_schema()
    else:
        import psycopg

        with psycopg.connect(url, autocommit=True) as conn:
            conn.execute("DROP SCHEMA public CASCADE")
            conn.execute("CREATE SCHEMA public")
            conn.execute((ROOT / "schema.sql").read_text())
    return db


@pytest.fixture
def ids(database):
    """Two customers; Alice has two recipients, Bob has one."""
    conn = database.connect()
    try:
        def insert(sql, params):
            return conn.query_one(sql + " RETURNING id", params)["id"]

        alice = insert("INSERT INTO customers (full_name, email) VALUES (?, ?)", ("Alice Test", "alice@example.com"))
        bob = insert("INSERT INTO customers (full_name, email) VALUES (?, ?)", ("Bob Test", "bob@example.com"))
        recipient_sql = "INSERT INTO recipients (customer_id, full_name, bank_name, account_number) VALUES (?, ?, ?, ?)"
        alice_r1 = insert(recipient_sql, (alice, "Alice Recipient One", "Test Bank", "1001"))
        alice_r2 = insert(recipient_sql, (alice, "Alice Recipient Two", "Test Bank", "1002"))
        bob_r1 = insert(recipient_sql, (bob, "Bob Recipient One", "Test Bank", "2001"))
        conn.commit()
    finally:
        conn.close()
    return SimpleNamespace(alice=alice, bob=bob, alice_r1=alice_r1, alice_r2=alice_r2, bob_r1=bob_r1)


@pytest.fixture
def app(database):
    return create_app(database.url)


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def add_transfer(database):
    """Insert a transfer straight into the database (bypassing the API)."""

    def _add(customer_id, recipient_id, amount="100.00", status="PENDING", created_at="2026-01-01T10:00:00Z"):
        amount = Decimal(amount)
        fee = calculate_fee(amount)
        conn = database.connect()
        try:
            row = conn.query_one(
                "INSERT INTO transfers (customer_id, recipient_id, amount, fee, total, status, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?) RETURNING id",
                (customer_id, recipient_id, amount, fee, amount + fee, status, created_at),
            )
            conn.commit()
        finally:
            conn.close()
        return row["id"]

    return _add
