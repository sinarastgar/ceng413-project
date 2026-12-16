"""Database setup. The connection string comes only from DATABASE_URL."""

from flask_sqlalchemy import SQLAlchemy
from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    pass


db = SQLAlchemy(model_class=Base)

LOCAL_SQLITE_URL = "sqlite:///local.db"


def normalise_database_url(url: str) -> str:
    """Turn the URL a platform gives into one SQLAlchemy understands.

    Hosting platforms often hand out `postgres://...` or `postgresql://...`.
    SQLAlchemy needs the driver name, and this app uses psycopg 3.
    An empty value means local development, which uses a SQLite file.
    """
    if not url:
        return LOCAL_SQLITE_URL
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url[len(prefix) :]
    return url
