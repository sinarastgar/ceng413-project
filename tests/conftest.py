"""Shared test setup: every test gets a fresh app with an in-memory SQLite database."""

import pytest

from app import create_app
from app.db import db


@pytest.fixture
def app():
    app = create_app(
        {
            "TESTING": True,
            "DATABASE_URL": "",
            "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
            "SECRET_KEY": "test-only-key",  # pragma: allowlist secret
            "SESSION_COOKIE_SECURE": False,
            "CSRF_DISABLED": True,
        }
    )
    with app.app_context():
        db.create_all()
        yield app
        db.session.remove()
        db.drop_all()


@pytest.fixture
def client(app):
    return app.test_client()
