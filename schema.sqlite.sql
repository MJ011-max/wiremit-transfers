-- SQLite version of schema.sql. Only used for local runs without PostgreSQL and
-- for the default (fast) test run. Same tables, columns and constraints as the
-- PostgreSQL schema; only the types and defaults differ.

CREATE TABLE IF NOT EXISTS customers (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    full_name   TEXT NOT NULL CHECK (trim(full_name) <> ''),
    email       TEXT NOT NULL UNIQUE,
    password_hash TEXT,
    created_at  TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
);

CREATE TABLE IF NOT EXISTS recipients (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    customer_id     INTEGER NOT NULL REFERENCES customers (id),
    full_name       TEXT NOT NULL CHECK (trim(full_name) <> ''),
    bank_name       TEXT NOT NULL,
    account_number  TEXT NOT NULL,
    country         TEXT NOT NULL DEFAULT 'Zimbabwe',
    currency        TEXT NOT NULL DEFAULT 'USD',
    created_at      TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    UNIQUE (customer_id, account_number),
    UNIQUE (id, customer_id)
);

CREATE TABLE IF NOT EXISTS transfers (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    customer_id   INTEGER NOT NULL REFERENCES customers (id),
    recipient_id  INTEGER NOT NULL,
    amount        NUMERIC NOT NULL CHECK (amount BETWEEN 10 AND 1000),
    fee           NUMERIC NOT NULL CHECK (fee >= 2.00),
    total         NUMERIC NOT NULL,
    status        TEXT NOT NULL DEFAULT 'PENDING'
                  CHECK (status IN ('PENDING', 'PAID', 'FAILED', 'CANCELLED')),
    destination_country TEXT NOT NULL DEFAULT 'Zimbabwe',
    currency       TEXT NOT NULL DEFAULT 'USD',
    created_at    TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
    CHECK (amount = round(amount, 2)),
    CHECK (fee = max(round(amount * 0.03, 2), 2.00)),
    CHECK (total = amount + fee),
    FOREIGN KEY (recipient_id, customer_id) REFERENCES recipients (id, customer_id)
);

CREATE INDEX IF NOT EXISTS idx_transfers_customer_created ON transfers (customer_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_transfers_pending_created ON transfers (created_at) WHERE status = 'PENDING';
CREATE INDEX IF NOT EXISTS idx_transfers_recipient ON transfers (recipient_id);
