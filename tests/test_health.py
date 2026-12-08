"""Tests for the health endpoints and the landing page."""

import pytest

from app import create_app


@pytest.fixture
def client():
    app = create_app({"TESTING": True, "DATABASE_URL": ""})
    return app.test_client()


def test_healthz_returns_200(client):
    response = client.get("/healthz")
    assert response.status_code == 200
    assert response.get_json() == {"status": "ok"}


def test_readyz_returns_200(client):
    response = client.get("/readyz")
    assert response.status_code == 200
    assert response.get_json()["status"] == "ready"


def test_readyz_never_shows_the_database_url():
    app = create_app({"TESTING": True, "DATABASE_URL": "postgresql://user:secret@db/app"})
    body = app.test_client().get("/readyz").get_data(as_text=True)
    assert "secret" not in body
    assert '"database_configured":true' in body.replace(" ", "")


def test_index_page_loads(client):
    response = client.get("/")
    assert response.status_code == 200
    assert b"QualityTrack" in response.data
