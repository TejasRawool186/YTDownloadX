"""SQLAlchemy 2 engine and session management with SQLite WAL support."""

from __future__ import annotations

from collections.abc import Generator
from pathlib import Path

from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from packages.media_core.config import Settings


class Base(DeclarativeBase):
    """Declarative base for all V2 ORM models."""


def create_db_engine(settings: Settings) -> Engine:
    """Create SQLAlchemy engine; configures SQLite WAL and foreign keys when using SQLite."""
    url = settings.resolved_database_url()
    connect_args: dict[str, object] = {}
    if url.startswith("sqlite:///"):
        db_file = Path(url.removeprefix("sqlite:///"))
        db_file.parent.mkdir(parents=True, exist_ok=True)
        connect_args["check_same_thread"] = False

    engine = create_engine(url, connect_args=connect_args, future=True)

    if url.startswith("sqlite"):

        @event.listens_for(engine, "connect")
        def _set_sqlite_pragmas(dbapi_conn, _connection_record) -> None:  # type: ignore[no-untyped-def]
            cursor = dbapi_conn.cursor()
            cursor.execute("PRAGMA journal_mode=WAL;")
            cursor.execute("PRAGMA foreign_keys=ON;")
            cursor.execute("PRAGMA synchronous=NORMAL;")
            cursor.close()

    return engine


def create_session_factory(engine: Engine) -> sessionmaker[Session]:
    """Return a configured sessionmaker."""
    return sessionmaker(bind=engine, autoflush=False, expire_on_commit=False, class_=Session)


def get_db_session(session_factory: sessionmaker[Session]) -> Generator[Session, None, None]:
    """Yield a transactional SQLAlchemy session."""
    db = session_factory()
    try:
        yield db
    finally:
        db.close()
