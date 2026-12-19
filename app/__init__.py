"""QualityTrack: a tracker for requirements, sprints and tests (CEng413 term project)."""

import logging
import os
import secrets

from flask import Flask, jsonify
from sqlalchemy import text

from .db import db, normalise_database_url
from .security import init_security

log = logging.getLogger(__name__)


def create_app(config: dict | None = None) -> Flask:
    """Build the Flask app. All settings come from environment variables."""
    app = Flask(__name__)
    app.config.update(
        APP_NAME=os.environ.get("APP_NAME", "QualityTrack"),
        DATABASE_URL=os.environ.get("DATABASE_URL", ""),
        SECRET_KEY=os.environ.get("SECRET_KEY", ""),
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=os.environ.get("SESSION_COOKIE_SECURE", "1") == "1",
        # 1 = add the fictional DentEase demo project at start-up (only if it is missing).
        SEED_DEMO=os.environ.get("SEED_DEMO", "0") == "1",
        # Unlocks Edit Mode. Missing or too short = everybody can only view (see access.py).
        EDIT_PASSWORD=os.environ.get("EDIT_PASSWORD", "").strip(),
    )
    if config:
        app.config.update(config)

    if not app.config["SECRET_KEY"]:
        # Fine for local runs. In production SECRET_KEY must be set, or every
        # restart (and every gunicorn worker) gets a different key.
        log.warning("SECRET_KEY is not set; using a random key for this process only.")
        app.config["SECRET_KEY"] = secrets.token_hex(32)

    app.config.setdefault(
        "SQLALCHEMY_DATABASE_URI", normalise_database_url(app.config["DATABASE_URL"])
    )
    app.config.setdefault("SQLALCHEMY_ENGINE_OPTIONS", {"pool_pre_ping": True})
    db.init_app(app)

    from . import models  # noqa: F401  (registers the tables)

    if app.config.get("CREATE_TABLES", True):
        with app.app_context():
            db.create_all()
            if app.config["SEED_DEMO"]:
                from .demo import seed_on_startup

                seed_on_startup()
            # gunicorn forks workers after this (preload_app); they must not share
            # the connections opened here.
            db.engine.dispose()

    init_security(app)

    # Health endpoints come first, before any login or other middleware.
    @app.get("/healthz")
    def healthz():
        """Liveness: the process is up and can answer."""
        return jsonify(status="ok")

    @app.get("/readyz")
    def readyz():
        """Readiness: the app may receive traffic (the database answers)."""
        try:
            db.session.execute(text("SELECT 1"))
            database_ok = True
        except Exception:  # any database error means "not ready"
            log.exception("Readiness check: database is not reachable")
            database_ok = False
        body = {
            "status": "ready" if database_ok else "not_ready",
            "database_configured": bool(app.config["DATABASE_URL"]),
            "database_ok": database_ok,
        }
        return jsonify(body), 200 if database_ok else 503

    from .views import register_views

    register_views(app)

    from .access import init_access

    init_access(app)

    from .demo import register_cli

    register_cli(app)
    return app
