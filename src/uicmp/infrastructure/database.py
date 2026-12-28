"""SQLite persistence foundation with durable append-only audit/event records."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

from sqlalchemy import DateTime, Integer, String, Text, create_engine, event, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker
from sqlalchemy.pool import StaticPool


SCHEMA_VERSION = 1


class Base(DeclarativeBase):
    """Base for infrastructure persistence models."""


class SchemaVersion(Base):
    __tablename__ = "schema_version"

    version: Mapped[int] = mapped_column(Integer, primary_key=True)
    applied_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class AuditEvent(Base):
    __tablename__ = "audit_events"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    actor_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    event_type: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    payload_json: Mapped[str] = mapped_column(Text, nullable=False)
    previous_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    event_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)


class LocalEvent(Base):
    __tablename__ = "local_events"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    aggregate_type: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    aggregate_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    event_type: Mapped[str] = mapped_column(String(100), nullable=False)
    payload_json: Mapped[str] = mapped_column(Text, nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(120), nullable=False, unique=True)


def build_engine(database_path: Path | str, *, busy_timeout_ms: int = 5000) -> Engine:
    """Create a local SQLite engine with FK enforcement and WAL durability."""
    if busy_timeout_ms < 100 or busy_timeout_ms > 60000:
        raise ValueError("busy_timeout_ms must be between 100 and 60000")
    raw_path = str(database_path)
    if raw_path == ":memory:":
        engine = create_engine(
            "sqlite+pysqlite://", connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
    else:
        path = Path(database_path).expanduser().resolve()
        path.parent.mkdir(parents=True, exist_ok=True)
        engine = create_engine(
            f"sqlite+pysqlite:///{path.as_posix()}",
            connect_args={"check_same_thread": False, "timeout": busy_timeout_ms / 1000},
        )

    @event.listens_for(engine, "connect")
    def _configure_sqlite(dbapi_connection: Any, _connection_record: Any) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute(f"PRAGMA busy_timeout={busy_timeout_ms}")
        cursor.execute("PRAGMA synchronous=FULL")
        if raw_path != ":memory:":
            cursor.execute("PRAGMA journal_mode=WAL")
        cursor.close()

    return engine


def initialize_database(engine: Engine) -> None:
    """Create the initial schema and install SQLite append-only protections.

    Future schema changes must be introduced as ordered migrations; this
    function deliberately refuses to silently downgrade a newer database.
    """
    with engine.begin() as connection:
        Base.metadata.create_all(connection)
        current = connection.execute(text("SELECT MAX(version) FROM schema_version")).scalar_one_or_none()
        if current is not None and current != SCHEMA_VERSION:
            raise RuntimeError(
                f"Database schema {current} requires an explicit migration to {SCHEMA_VERSION}."
            )
        if current is None:
            connection.execute(
                text("INSERT INTO schema_version(version, applied_at) VALUES (:version, :applied_at)"),
                {"version": SCHEMA_VERSION, "applied_at": datetime.now(timezone.utc)},
            )
        for table in ("audit_events", "local_events"):
            connection.exec_driver_sql(
                f"CREATE TRIGGER IF NOT EXISTS trg_{table}_no_update "
                f"BEFORE UPDATE ON {table} BEGIN SELECT RAISE(ABORT, 'append-only table'); END"
            )
            connection.exec_driver_sql(
                f"CREATE TRIGGER IF NOT EXISTS trg_{table}_no_delete "
                f"BEFORE DELETE ON {table} BEGIN SELECT RAISE(ABORT, 'append-only table'); END"
            )


def make_session_factory(engine: Engine) -> sessionmaker:
    """Return short-lived, non-expiring SQLAlchemy sessions."""
    return sessionmaker(bind=engine, expire_on_commit=False, autoflush=False)
