"""Database engine, session factory, and declarative base.

Uses synchronous SQLAlchemy 2.0. SQLite is the zero-config local default;
PostgreSQL is used in production via ``CLOSEOUT_DATABASE_URL``.
"""
from __future__ import annotations

import datetime as dt
from collections.abc import Generator

from sqlalchemy import DateTime, create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session, mapped_column, sessionmaker
from sqlalchemy.pool import StaticPool

from app.config import get_settings

settings = get_settings()


def _make_engine():
    if settings.is_sqlite:
        connect_args = {"check_same_thread": False}
        # For in-memory test DBs, StaticPool keeps a single shared connection.
        if ":memory:" in settings.database_url:
            return create_engine(
                settings.database_url,
                connect_args=connect_args,
                poolclass=StaticPool,
                future=True,
            )
        return create_engine(settings.database_url, connect_args=connect_args, future=True)
    return create_engine(settings.database_url, pool_pre_ping=True, future=True)


engine = _make_engine()
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False, future=True)


@event.listens_for(engine, "connect")
def _sqlite_pragmas(dbapi_conn, _record):  # pragma: no cover - driver glue
    if settings.is_sqlite:
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA journal_mode=WAL")
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()


def utcnow() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


class Base(DeclarativeBase):
    """Declarative base with created/updated timestamps."""

    created_at = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def create_all() -> None:
    """Create tables directly (used for tests / SQLite bootstrap)."""
    from app import models  # noqa: F401  ensure models are imported/registered

    Base.metadata.create_all(bind=engine)
