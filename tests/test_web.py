import re


def csrf_from(response):
    match = re.search(r'name="csrf_token" value="([^"]+)"', response.get_data(as_text=True))
    assert match
    return match.group(1)


def test_signup_creates_customer_and_opens_dashboard(client):
    page = client.get("/signup")
    response = client.post(
        "/signup",
        data={
            "csrf_token": csrf_from(page),
            "full_name": "Test Customer",
            "email": "new.customer@example.com",
            "password": "strong-password",
            "confirm_password": "strong-password",
        },
        follow_redirects=True,
    )
    assert response.status_code == 200
    assert b"Hello, Test Customer" in response.data


def test_signup_rejects_mismatched_passwords(client):
    page = client.get("/signup")
    response = client.post(
        "/signup",
        data={
            "csrf_token": csrf_from(page),
            "full_name": "Test Customer",
            "email": "mismatch@example.com",
            "password": "strong-password",
            "confirm_password": "different-password",
        },
        follow_redirects=True,
    )
    assert b"Passwords do not match" in response.data


def test_browser_user_can_save_recipient_and_make_payment(client):
    page = client.get("/signup")
    client.post(
        "/signup",
        data={
            "csrf_token": csrf_from(page),
            "full_name": "Payment User",
            "email": "payment.user@example.com",
            "password": "strong-password",
            "confirm_password": "strong-password",
        },
    )

    dashboard = client.get("/")
    recipient_response = client.post(
        "/recipients",
        data={
            "csrf_token": csrf_from(dashboard),
            "name": "Jane Doe",
            "bank": "Test Bank",
            "account": "12345678",
        },
        follow_redirects=True,
    )
    assert b"Recipient saved" in recipient_response.data

    dashboard = client.get("/")
    recipient_id = re.search(r'<option value="(\d+)"[^>]*>\s*Jane Doe', dashboard.get_data(as_text=True)).group(1)
    payment = client.post(
        "/payments",
        data={
            "csrf_token": csrf_from(dashboard),
            "recipient_id": recipient_id,
            "amount": "83.33",
        },
        follow_redirects=True,
    )
    assert b"Payment created: USD 85.83" in payment.data
    assert b"PENDING" in payment.data
