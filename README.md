# Wiremit transfers service

First version of a transfers service: customers send USD to saved recipients. The fee is
**3% of the amount, minimum USD 2.00**, the customer pays **amount + fee**, and amounts must be
between **USD 10 and USD 1,000**.

Python 3.12 · Flask · PostgreSQL 16 · Docker Compose · GitHub Actions

## Where I focused, and why

> **TODO (candidate): replace this section with your own words before submitting.**

I attempted every task and got each part working, then spent most of my time on the **backend**
(strict input validation, money handled as `Decimal` end to end, race-safe cancellation, tests
that fail when the code is wrong) and the **data layer** (constraints that make bad rows
impossible, such as a composite foreign key so a transfer's recipient must belong to its
customer). I chose these because correctness matters most for code that moves money.

## Quick start

Needs Docker with Compose.

```bash
docker compose up --build
```

This starts PostgreSQL, loads `schema.sql` and `seed.sql` the first time, and starts the API on
<http://localhost:8000>. The defaults are throw-away local values; to change them, copy
`.env.example` to `.env` and edit it (`.env` is git-ignored).

```bash
curl localhost:8000/health
curl localhost:8000/customers/1/transfers
```

To wipe the database and reload the sample data: `docker compose down -v && docker compose up --build`.

### Run the SQL queries

```bash
docker compose exec -T db sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB"' < queries.sql
```

### Run without Docker

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
DATABASE_URL=sqlite:///transfers.db flask --app app.wsgi run      # SQLite, empty database
# or, with your own PostgreSQL that already has schema.sql loaded:
# DATABASE_URL=postgresql://user:password@localhost:5432/transfers flask --app app.wsgi run
```

## Run the tests

```bash
pip install -r requirements-dev.txt
pytest
```

By default tests run against a throw-away SQLite file, so they need no setup. To run the same
tests against PostgreSQL (CI does this), point `TEST_DATABASE_URL` at an **empty, disposable**
database. The test run drops and recreates its `public` schema:

```bash
TEST_DATABASE_URL=postgresql://postgres:postgres@localhost:5432/transfers_test pytest
```

## API

| Endpoint | Behaviour |
|---|---|
| `GET /health` | `200 {"status":"ok"}`; `503` if the database cannot be reached |
| `POST /transfers` | Body `{"customerId", "recipientId", "amount"}`. `201` with the saved `PENDING` transfer and a `Location` header; `400` with a clear message for invalid input |
| `GET /transfers/{id}` | The transfer, or `404` |
| `PATCH /transfers/{id}/cancel` | Cancels a `PENDING` transfer; `409` if it is not `PENDING`; `404` if unknown |
| `GET /customers/{id}/transfers` | Newest first. Optional `?status=PENDING\|PAID\|FAILED\|CANCELLED` (case-insensitive); `404` for an unknown customer, `400` for an unknown status |

Errors are always JSON: `{"error": "...", "details": [...]}`.

Example response:

```json
{"id": 13, "customerId": 1, "recipientId": 1, "amount": "100.00", "fee": "3.00",
 "total": "103.00", "status": "PENDING", "createdAt": "2026-12-10T19:29:09.520Z"}
```

## Demo walkthrough

Uses the sample data (customer 1 owns recipients 1 and 2; customer 2 owns recipient 3).

```bash
# create a transfer
curl -i -X POST localhost:8000/transfers -H 'content-type: application/json' \
  -d '{"customerId":1,"recipientId":1,"amount":100}'

# invalid: amount too small / recipient belongs to someone else
curl -X POST localhost:8000/transfers -d '{"customerId":1,"recipientId":1,"amount":5}'
curl -X POST localhost:8000/transfers -d '{"customerId":1,"recipientId":3,"amount":100}'

# cancel it, then try again (409)
curl -X PATCH localhost:8000/transfers/13/cancel
curl -i -X PATCH localhost:8000/transfers/13/cancel

# list
curl 'localhost:8000/customers/1/transfers?status=cancelled'
```

## Project layout

```
schema.sql            PostgreSQL schema (Task 1)
seed.sql              Sample data: 4 customers, 5 recipients, 12 transfers (Task 1)
queries.sql           The three required queries (Task 1)
schema.sqlite.sql     Same schema for SQLite (local runs and default tests)
app/fees.py           Fixed fee calculation (Task 2)
app/validation.py     Request-body validation
app/repository.py     All SQL used by the API
app/api.py            Endpoints and JSON error handling (Task 3)
app/db.py             Small PostgreSQL/SQLite connection layer
tests/                Fee unit tests and API tests
Dockerfile, docker-compose.yml, .env.example, .github/workflows/ci.yml   (Task 4)
```

## Decisions and assumptions

- **Fee rounding.** The fee is rounded to the nearest cent, halves up, using `Decimal`. The
  colleague's function used `0.3` (30%), `fee == 2` (a comparison, so the minimum never applied),
  `round(fee)` (whole dollars) and binary floats. All four are explained in `app/fees.py`.
- **Unknown customer or recipient on `POST /transfers` returns 400**, not 404, because the brief
  asks for 400 on invalid input and the ids are part of the request body. `GET` and `PATCH`
  on an unknown id return 404.
- **Amounts are JSON numbers with at most 2 decimal places.** `"100"` (a string), `10.555`,
  `true` and `NaN` are rejected. Money is returned as strings (`"103.00"`) so no client rounds
  it as a float.
- **Query (b) leaves out `FAILED` and `CANCELLED` transfers**, because no money moves and no fee is
  earned on them. Delete one line in `queries.sql` to count everything. "This month" follows the
  database session's time zone.
- **Sample data is dated relative to when it is loaded** (`now() - interval ...`) so the queries
  always show something. Query (b) therefore depends on the day of the month you load it.
- **Cancelling is atomic.** `UPDATE ... WHERE id = ? AND status = 'PENDING'` means two
  simultaneous requests cannot both succeed, and a transfer that was just paid cannot be cancelled.
- **The database enforces the rules too:** status values, amount range, `total = amount + fee`,
  minimum fee, and that a transfer's recipient belongs to its customer.
- **SQLite fallback.** The brief allows SQLite. PostgreSQL is the main target; the SQLite schema
  exists so the tests and local runs need no server. CI runs the tests on both.
- Customers and recipients exist only as sample data; creating them is outside this brief.

## What I did not finish

- No authentication: anyone who can reach the API can act for any customer.
- No endpoints to move a transfer to `PAID` or `FAILED`; that needs the payment provider.
- No pagination on the transfer list.

## What I would do next

1. **Idempotency keys** on `POST /transfers`, so a retried request cannot create a duplicate payment.
2. Authentication, and take the customer from the login instead of the request body.
3. Pagination, plus an index review once there is real data volume.
4. A connection pool (a new connection per request is fine for a first version, not for load).
5. Database migrations (e.g. Alembic) instead of loading `schema.sql` on first start.
6. Structured logging, request ids and metrics; an OpenAPI description of the API.
7. Fees and limits in configuration or a table, so a pricing change does not need a deploy.
