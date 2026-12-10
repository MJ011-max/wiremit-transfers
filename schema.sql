-- Wiremit transfers service: PostgreSQL schema.
-- Loaded automatically by docker-compose (see docker-compose.yml).

CREATE TABLE customers (
    id          BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    full_name   VARCHAR(120) NOT NULL CHECK (btrim(full_name) <> ''),
    email       VARCHAR(254) NOT NULL UNIQUE,
    created_at  TIMESTAMPTZ  NOT NULL DEFAULT now()
);

CREATE TABLE recipients (
    id              BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    customer_id     BIGINT       NOT NULL REFERENCES customers (id),
    full_name       VARCHAR(120) NOT NULL CHECK (btrim(full_name) <> ''),
    bank_name       VARCHAR(120) NOT NULL,
    account_number  VARCHAR(34)  NOT NULL,
    created_at      TIMESTAMPTZ  NOT NULL DEFAULT now(),
    -- A customer cannot save the same account twice.
    UNIQUE (customer_id, account_number),
    -- Lets transfers reference (recipient, customer) together, see below.
    UNIQUE (id, customer_id)
);

CREATE TABLE transfers (
    id            BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    customer_id   BIGINT        NOT NULL REFERENCES customers (id),
    recipient_id  BIGINT        NOT NULL,
    amount        NUMERIC(12,2) NOT NULL CHECK (amount BETWEEN 10 AND 1000),
    fee           NUMERIC(12,2) NOT NULL CHECK (fee >= 2.00),
    total         NUMERIC(12,2) NOT NULL,
    status        VARCHAR(10)   NOT NULL DEFAULT 'PENDING'
                  CHECK (status IN ('PENDING', 'PAID', 'FAILED', 'CANCELLED')),
    created_at    TIMESTAMPTZ   NOT NULL DEFAULT now(),
    -- The customer pays the amount plus the fee.
    CHECK (total = amount + fee),
    -- Composite foreign key: the database itself guarantees that the recipient
    -- belongs to the customer who is sending the money.
    FOREIGN KEY (recipient_id, customer_id) REFERENCES recipients (id, customer_id)
);

-- "A customer's transfers, newest first" (GET /customers/{id}/transfers).
CREATE INDEX idx_transfers_customer_created ON transfers (customer_id, created_at DESC);
-- "PENDING transfers older than X": a small partial index.
CREATE INDEX idx_transfers_pending_created ON transfers (created_at) WHERE status = 'PENDING';
-- Joins from recipients back to their transfers.
CREATE INDEX idx_transfers_recipient ON transfers (recipient_id);
