"""All SQL for the transfers service lives here."""

TRANSFER_COLUMNS = (
    "id, customer_id, recipient_id, amount, fee, total, status, "
    "currency, destination_country, created_at"
)
VALID_STATUSES = ("PENDING", "PAID", "FAILED", "CANCELLED")


def customer_exists(conn, customer_id: int) -> bool:
    return conn.query_one("SELECT id FROM customers WHERE id = ?", (customer_id,)) is not None


def get_recipient(conn, recipient_id: int):
    return conn.query_one(
        "SELECT id, customer_id, country, currency FROM recipients WHERE id = ?",
        (recipient_id,),
    )


def insert_transfer(
    conn, customer_id, recipient_id, amount, fee, total,
    currency="USD", destination_country="Zimbabwe",
) -> dict:
    row = conn.query_one(
        f"""
        INSERT INTO transfers (
            customer_id, recipient_id, amount, fee, total, status,
            currency, destination_country
        )
        VALUES (?, ?, ?, ?, ?, 'PENDING', ?, ?)
        RETURNING {TRANSFER_COLUMNS}
        """,
        (customer_id, recipient_id, amount, fee, total, currency, destination_country),
    )
    conn.commit()
    return row


def get_transfer(conn, transfer_id: int):
    return conn.query_one(
        f"SELECT {TRANSFER_COLUMNS} FROM transfers WHERE id = ?", (transfer_id,)
    )


def cancel_pending_transfer(conn, transfer_id: int):
    """Cancel the transfer only if it is still PENDING.

    Doing the status check inside the UPDATE (rather than read, then write)
    means two simultaneous cancel/pay requests cannot both succeed.
    Returns the updated row, or None if no PENDING transfer matched.
    """
    row = conn.query_one(
        f"""
        UPDATE transfers SET status = 'CANCELLED'
        WHERE id = ? AND status = 'PENDING'
        RETURNING {TRANSFER_COLUMNS}
        """,
        (transfer_id,),
    )
    conn.commit()
    return row


def list_customer_transfers(conn, customer_id: int, status=None) -> list:
    sql = f"SELECT {TRANSFER_COLUMNS} FROM transfers WHERE customer_id = ?"
    params = [customer_id]
    if status is not None:
        sql += " AND status = ?"
        params.append(status)
    sql += " ORDER BY created_at DESC, id DESC"
    return conn.query(sql, params)
