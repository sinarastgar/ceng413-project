"""Tests for the health endpoints and the landing page."""

from app import create_app


def test_healthz_returns_200(client):
    response = client.get("/healthz")
    assert response.status_code == 200
    assert response.get_json() == {"status": "ok"}


def test_readyz_returns_200_when_database_answers(client):
    response = client.get("/readyz")
    assert response.status_code == 200
    body = response.get_json()
    assert body["status"] == "ready"
    assert body["database_ok"] is True


def test_readyz_never_shows_the_database_url():
    app = create_app(
        {
            "TESTING": True,
            "DATABASE_URL": "postgresql://user:secret@db.invalid/app",  # pragma: allowlist secret
            "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
            "SECRET_KEY": "test-only-key",  # pragma: allowlist secret
        }
    )
    body = app.test_client().get("/readyz").get_data(as_text=True)
    assert "secret" not in body
    assert '"database_configured":true' in body.replace(" ", "")


def test_index_page_loads(client):
    response = client.get("/")
    assert response.status_code == 200
    assert b"QualityTrack" in response.data


def test_security_headers_are_set(client):
    headers = client.get("/").headers
    assert headers["X-Content-Type-Options"] == "nosniff"
    assert headers["X-Frame-Options"] == "DENY"
    assert "default-src 'self'" in headers["Content-Security-Policy"]
