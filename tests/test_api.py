import pytest

MISSING = object()  # marks a field to leave out of the request body


def valid_body(ids, **overrides):
    body = {"customerId": ids.alice, "recipientId": ids.alice_r1, "amount": 100}
    body.update(overrides)
    return {key: value for key, value in body.items() if value is not MISSING}


# ---- GET /health ---------------------------------------------------------------

def test_health_ok(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.get_json() == {"status": "ok"}


def test_health_reports_an_error_when_database_is_unreachable(app, client, monkeypatch):
    def cannot_connect():
        raise ConnectionError("database is down")

    monkeypatch.setattr(app.config["DATABASE"], "connect", cannot_connect)
    response = client.get("/health")
    assert response.status_code == 503
    assert response.get_json()["status"] == "error"


# ---- POST /transfers -----------------------------------------------------------

def test_create_transfer_returns_201_and_saves_it_as_pending(client, ids):
    response = client.post("/transfers", json=valid_body(ids))

    assert response.status_code == 201
    created = response.get_json()
    assert created["amount"] == "100.00"
    assert created["fee"] == "3.00"
    assert created["total"] == "103.00"
    assert created["status"] == "PENDING"
    assert created["customerId"] == ids.alice
    assert created["recipientId"] == ids.alice_r1
    assert response.headers["Location"] == f"/transfers/{created['id']}"

    # It was really saved.
    fetched = client.get(f"/transfers/{created['id']}")
    assert fetched.status_code == 200
    assert fetched.get_json() == created


@pytest.mark.parametrize(
    "amount, fee, total",
    [
        (10, "2.00", "12.00"),        # lowest allowed amount, minimum fee
        (50, "2.00", "52.00"),        # 3% would be 1.50, so the minimum applies
        (66.67, "2.00", "68.67"),     # decimal amount
        (1000, "30.00", "1030.00"),   # highest allowed amount
    ],
)
def test_fee_and_total_for_various_amounts(client, ids, amount, fee, total):
    response = client.post("/transfers", json=valid_body(ids, amount=amount))
    assert response.status_code == 201
    assert response.get_json()["fee"] == fee
    assert response.get_json()["total"] == total


@pytest.mark.parametrize(
    "overrides, message",
    [
        ({"amount": 9.99}, "between 10.00 and 1000.00"),
        ({"amount": 1000.01}, "between 10.00 and 1000.00"),
        ({"amount": 0}, "between 10.00 and 1000.00"),
        ({"amount": -5}, "between 10.00 and 1000.00"),
        ({"amount": 10.555}, "at most 2 decimal places"),
        ({"amount": "100"}, "amount must be a number"),
        ({"amount": True}, "amount must be a number"),
        ({"amount": None}, "amount is required"),
        ({"amount": MISSING}, "amount is required"),
        ({"customerId": MISSING}, "customerId is required"),
        ({"recipientId": MISSING}, "recipientId is required"),
        ({"customerId": "1"}, "customerId must be a positive whole number"),
        ({"customerId": 0}, "customerId must be a positive whole number"),
        ({"recipientId": 1.5}, "recipientId must be a positive whole number"),
        ({"recipientId": True}, "recipientId must be a positive whole number"),
        ({"customerId": 10**30}, "customerId must be a positive whole number"),
    ],
)
def test_invalid_input_returns_400_with_a_clear_message(client, ids, overrides, message):
    response = client.post("/transfers", json=valid_body(ids, **overrides))
    assert response.status_code == 400
    assert message in response.get_json()["error"]


def test_all_problems_are_reported_together(client):
    response = client.post("/transfers", json={})
    assert response.status_code == 400
    assert len(response.get_json()["details"]) == 3


@pytest.mark.parametrize(
    "raw, message",
    [
        (b"", "valid JSON"),
        (b"{not json", "valid JSON"),
        (b'{"amount": NaN}', "valid JSON"),
        (b"[1, 2, 3]", "JSON object"),
    ],
)
def test_malformed_body_returns_400(client, raw, message):
    response = client.post("/transfers", data=raw, content_type="application/json")
    assert response.status_code == 400
    assert message in response.get_json()["error"]


def test_unknown_customer_is_rejected(client, ids):
    response = client.post("/transfers", json=valid_body(ids, customerId=999999))
    assert response.status_code == 400
    assert "customer 999999 does not exist" in response.get_json()["error"]


def test_unknown_recipient_is_rejected(client, ids):
    response = client.post("/transfers", json=valid_body(ids, recipientId=999999))
    assert response.status_code == 400
    assert "recipient 999999 does not exist" in response.get_json()["error"]


def test_recipient_must_belong_to_the_customer(client, ids):
    # bob_r1 is a real recipient, but it belongs to Bob, not Alice.
    response = client.post("/transfers", json=valid_body(ids, recipientId=ids.bob_r1))
    assert response.status_code == 400
    assert "does not belong to customer" in response.get_json()["error"]


def test_rejected_requests_save_nothing(client, ids):
    client.post("/transfers", json=valid_body(ids, amount=5))
    client.post("/transfers", json=valid_body(ids, recipientId=ids.bob_r1))
    assert client.get(f"/customers/{ids.alice}/transfers").get_json() == []


# ---- GET /transfers/{id} -------------------------------------------------------

def test_get_transfer_404_when_missing(client, ids):
    response = client.get("/transfers/424242")
    assert response.status_code == 404
    assert "not found" in response.get_json()["error"]


@pytest.mark.parametrize("path", ["/transfers/abc", "/transfers/-1", f"/transfers/{10**30}"])
def test_get_transfer_with_nonsense_id_is_a_json_404(client, path):
    response = client.get(path)
    assert response.status_code == 404
    assert "error" in response.get_json()


# ---- PATCH /transfers/{id}/cancel ----------------------------------------------

def test_cancel_pending_transfer(client, ids):
    created = client.post("/transfers", json=valid_body(ids)).get_json()

    response = client.patch(f"/transfers/{created['id']}/cancel")

    assert response.status_code == 200
    assert response.get_json()["status"] == "CANCELLED"
    assert client.get(f"/transfers/{created['id']}").get_json()["status"] == "CANCELLED"


def test_cancelling_twice_returns_409(client, ids):
    created = client.post("/transfers", json=valid_body(ids)).get_json()
    client.patch(f"/transfers/{created['id']}/cancel")

    response = client.patch(f"/transfers/{created['id']}/cancel")

    assert response.status_code == 409
    assert "CANCELLED" in response.get_json()["error"]


@pytest.mark.parametrize("status", ["PAID", "FAILED", "CANCELLED"])
def test_only_pending_transfers_can_be_cancelled(client, ids, add_transfer, status):
    transfer_id = add_transfer(ids.alice, ids.alice_r1, status=status)

    response = client.patch(f"/transfers/{transfer_id}/cancel")

    assert response.status_code == 409
    assert client.get(f"/transfers/{transfer_id}").get_json()["status"] == status  # unchanged


def test_cancel_unknown_transfer_returns_404(client):
    assert client.patch("/transfers/424242/cancel").status_code == 404


# ---- GET /customers/{id}/transfers ---------------------------------------------

def test_list_is_newest_first_and_only_the_customers_own(client, ids, add_transfer):
    oldest = add_transfer(ids.alice, ids.alice_r1, created_at="2026-01-01T10:00:00Z")
    newest = add_transfer(ids.alice, ids.alice_r2, created_at="2026-03-01T10:00:00Z")
    middle = add_transfer(ids.alice, ids.alice_r1, created_at="2026-02-01T10:00:00Z")
    add_transfer(ids.bob, ids.bob_r1, created_at="2026-04-01T10:00:00Z")  # someone else's

    response = client.get(f"/customers/{ids.alice}/transfers")

    assert response.status_code == 200
    assert [t["id"] for t in response.get_json()] == [newest, middle, oldest]


def test_list_can_be_filtered_by_status(client, ids, add_transfer):
    add_transfer(ids.alice, ids.alice_r1, status="PENDING", created_at="2026-01-01T10:00:00Z")
    paid_new = add_transfer(ids.alice, ids.alice_r1, status="PAID", created_at="2026-02-01T10:00:00Z")
    paid_old = add_transfer(ids.alice, ids.alice_r1, status="PAID", created_at="2026-01-15T10:00:00Z")

    response = client.get(f"/customers/{ids.alice}/transfers?status=PAID")

    assert response.status_code == 200
    assert [t["id"] for t in response.get_json()] == [paid_new, paid_old]


def test_status_filter_ignores_letter_case(client, ids, add_transfer):
    add_transfer(ids.alice, ids.alice_r1, status="FAILED")
    response = client.get(f"/customers/{ids.alice}/transfers?status=failed")
    assert response.status_code == 200
    assert len(response.get_json()) == 1


def test_invalid_status_filter_returns_400(client, ids):
    response = client.get(f"/customers/{ids.alice}/transfers?status=DONE")
    assert response.status_code == 400
    assert "PENDING" in response.get_json()["error"]


def test_list_for_unknown_customer_returns_404(client):
    assert client.get("/customers/424242/transfers").status_code == 404


def test_customer_with_no_transfers_gets_an_empty_list(client, ids):
    response = client.get(f"/customers/{ids.bob}/transfers")
    assert response.status_code == 200
    assert response.get_json() == []


# ---- database boundary checks -------------------------------------------------

@pytest.mark.parametrize(
    "fee, total",
    [
        ("2.50", "102.50"),  # Wrong fee for a USD 100 transfer.
        ("3.00", "104.00"),  # Correct fee, wrong total.
    ],
)
def test_database_rejects_inconsistent_transfer_money(app, ids, fee, total):
    conn = app.config["DATABASE"].connect()
    try:
        with pytest.raises(Exception):
            conn.query(
                "INSERT INTO transfers "
                "(customer_id, recipient_id, amount, fee, total, status) "
                "VALUES (?, ?, ?, ?, ?, 'PENDING')",
                (ids.alice, ids.alice_r1, 100, fee, total),
            )
            conn.commit()
        conn.rollback()
    finally:
        conn.close()
