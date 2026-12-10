"""Wiremit transfers service."""

import os

from flask import Flask

from .db import Database


def create_app(database_url=None) -> Flask:
    """Build the Flask app. The database comes from DATABASE_URL, e.g.

    postgresql://user:password@host:5432/dbname   (production, docker-compose)
    sqlite:///transfers.db                        (local runs, default tests)
    """
    app = Flask(__name__)
    app.json.sort_keys = False  # keep fields in the order we write them

    database = Database(database_url or os.environ.get("DATABASE_URL"))
    if database.is_sqlite:
        database.init_sqlite_schema()
    app.config["DATABASE"] = database

    from .api import bp

    app.register_blueprint(bp)
    return app
