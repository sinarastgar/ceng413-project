"""Shared test setup: every test gets a fresh app with an in-memory SQLite database."""

import time

import pytest

from app import create_app
from app.access import EDIT_PROOF, EDIT_UNTIL, password_proof
from app.db import db

TEST_PASSWORD = "only-for-tests-123"  # pragma: allowlist secret


def edit_client(app):
    """A browser that is already in Edit Mode."""
    client = app.test_client()
    with app.test_request_context():
        proof = password_proof()
    with client.session_transaction() as session:
        session[EDIT_PROOF] = proof
        session[EDIT_UNTIL] = int(time.time()) + 600
    return client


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
            "EDIT_PASSWORD": TEST_PASSWORD,
        }
    )
    with app.app_context():
        db.create_all()
        yield app
        db.session.remove()
        db.drop_all()


@pytest.fixture
def client(app):
    """The feature tests work in Edit Mode; test_access.py covers View Mode."""
    return edit_client(app)
