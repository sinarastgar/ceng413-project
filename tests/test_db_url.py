"""DATABASE_URL is turned into a SQLAlchemy URL with the psycopg driver."""

import pytest

from app.db import LOCAL_SQLITE_URL, normalise_database_url


@pytest.mark.parametrize(
    ("given", "expected"),
    [
        ("", LOCAL_SQLITE_URL),
        ("postgres://u:p@h:5432/d", "postgresql+psycopg://u:p@h:5432/d"),
        ("postgresql://u:p@h/d", "postgresql+psycopg://u:p@h/d"),
        ("postgresql+psycopg://u:p@h/d", "postgresql+psycopg://u:p@h/d"),
        ("sqlite:///other.db", "sqlite:///other.db"),
    ],
)
def test_normalise_database_url(given, expected):
    assert normalise_database_url(given) == expected
