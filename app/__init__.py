"""QualityTrack: a tracker for requirements, sprints and tests (CEng413 term project)."""

import os

from flask import Flask, jsonify, render_template


def create_app(config: dict | None = None) -> Flask:
    """Build the Flask app. All settings come from environment variables."""
    app = Flask(__name__)
    app.config.update(
        APP_NAME=os.environ.get("APP_NAME", "QualityTrack"),
        DATABASE_URL=os.environ.get("DATABASE_URL", ""),
    )
    if config:
        app.config.update(config)

    # Health endpoints come first, before any login or other middleware.
    @app.get("/healthz")
    def healthz():
        """Liveness: the process is up and can answer."""
        return jsonify(status="ok")

    @app.get("/readyz")
    def readyz():
        """Readiness: the app may receive traffic."""
        return jsonify(status="ready", database_configured=bool(app.config["DATABASE_URL"]))

    @app.get("/")
    def index():
        return render_template("index.html", app_name=app.config["APP_NAME"])

    return app
