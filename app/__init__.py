"""Wiremit transfers service."""

import os
import secrets

from flask import Flask

from .db import Database


def create_app(database_url=None) -> Flask:
    """Build the Flask app. The database comes from DATABASE_URL, e.g.

    postgresql://user:password@host:5432/dbname   (production, docker-compose)
    sqlite:///transfers.db                        (local runs, default tests)
    """
    app = Flask(__name__)
    app.secret_key = os.environ.get("SECRET_KEY") or secrets.token_hex(32)
    app.json.sort_keys = False  # keep fields in the order we write them
    app.config["SESSION_COOKIE_HTTPONLY"] = True
    app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
    app.config["SESSION_COOKIE_SECURE"] = os.environ.get("COOKIE_SECURE", "").lower() == "true"

    database = Database(database_url or os.environ.get("DATABASE_URL"))
    if database.is_sqlite:
        database.init_sqlite_schema()
    app.config["DATABASE"] = database

    from .api import bp
    from .web import web_bp

    app.register_blueprint(bp)
    app.register_blueprint(web_bp)
    return app
