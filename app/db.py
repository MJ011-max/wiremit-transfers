"""Tiny database layer that works with PostgreSQL (production) and SQLite.

The brief allows SQLite as a fallback, and it makes local runs and fast tests
possible without a database server. PostgreSQL is the primary target: the
schema in ``schema.sql`` is what docker-compose loads.

All SQL in the app is written with ``?`` placeholders; ``Connection`` rewrites
them to ``%s`` for PostgreSQL. Rows come back as plain dicts.
"""

import sqlite3
from decimal import Decimal
from pathlib import Path

# sqlite3 cannot bind Decimal values by default.
sqlite3.register_adapter(Decimal, str)

SQLITE_SCHEMA = Path(__file__).resolve().parent.parent / "schema.sqlite.sql"


class Connection:
    def __init__(self, raw, is_sqlite: bool):
        self._raw = raw
        self.is_sqlite = is_sqlite

    def _prepare(self, sql: str) -> str:
        return sql if self.is_sqlite else sql.replace("?", "%s")

    def query(self, sql: str, params=()) -> list:
        sql = self._prepare(sql)
        if self.is_sqlite:
            cursor = self._raw.execute(sql, tuple(params))
            return [dict(row) for row in cursor.fetchall()]
        with self._raw.cursor() as cursor:
            cursor.execute(sql, tuple(params))
            return cursor.fetchall() if cursor.description else []

    def query_one(self, sql: str, params=()):
        rows = self.query(sql, params)
        return rows[0] if rows else None

    def commit(self):
        self._raw.commit()

    def rollback(self):
        self._raw.rollback()

    def close(self):
        # Closing without commit() discards any uncommitted work.
        self._raw.close()


class Database:
    def __init__(self, url: str):
        if not url:
            raise RuntimeError("DATABASE_URL is not set")
        self.url = url
        self.is_sqlite = url.startswith("sqlite:")

    def connect(self) -> Connection:
        if self.is_sqlite:
            path = self.url.split("sqlite:///", 1)[1]
            raw = sqlite3.connect(path, timeout=5, check_same_thread=False)
            raw.row_factory = sqlite3.Row
            raw.execute("PRAGMA foreign_keys = ON")
            return Connection(raw, is_sqlite=True)

        import psycopg
        from psycopg.rows import dict_row

        raw = psycopg.connect(self.url, row_factory=dict_row, connect_timeout=3)
        return Connection(raw, is_sqlite=False)

    def init_sqlite_schema(self):
        """Create the tables for the SQLite fallback (PostgreSQL loads schema.sql itself)."""
        conn = self.connect()
        try:
            conn._raw.executescript(SQLITE_SCHEMA.read_text())
            columns = conn._raw.execute("PRAGMA table_info(customers)").fetchall()
            if not any(column[1] == "password_hash" for column in columns):
                conn._raw.execute("ALTER TABLE customers ADD COLUMN password_hash TEXT")
            recipient_columns = conn._raw.execute("PRAGMA table_info(recipients)").fetchall()
            if not any(column[1] == "country" for column in recipient_columns):
                conn._raw.execute("ALTER TABLE recipients ADD COLUMN country TEXT NOT NULL DEFAULT 'Zimbabwe'")
            if not any(column[1] == "currency" for column in recipient_columns):
                conn._raw.execute("ALTER TABLE recipients ADD COLUMN currency TEXT NOT NULL DEFAULT 'USD'")
            transfer_columns = conn._raw.execute("PRAGMA table_info(transfers)").fetchall()
            if not any(column[1] == "destination_country" for column in transfer_columns):
                conn._raw.execute("ALTER TABLE transfers ADD COLUMN destination_country TEXT NOT NULL DEFAULT 'Zimbabwe'")
            if not any(column[1] == "currency" for column in transfer_columns):
                conn._raw.execute("ALTER TABLE transfers ADD COLUMN currency TEXT NOT NULL DEFAULT 'USD'")
            conn.commit()
        finally:
            conn.close()
