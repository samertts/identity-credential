from pathlib import Path

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from uicmp.infrastructure.database import (
    AuditEvent,
    LocalEvent,
    build_engine,
    initialize_database,
    make_session_factory,
)
from uicmp.infrastructure.paths import resolve_app_paths


def test_paths_use_windows_local_app_data_without_creating_it(tmp_path: Path) -> None:
    paths = resolve_app_paths(env={"LOCALAPPDATA": str(tmp_path / "local")})
    assert paths.database == (tmp_path / "local" / "UICMP" / "data" / "identity_credential.sqlite3")
    assert not paths.root.exists()
    paths.ensure_directories()
    assert paths.database.parent.is_dir()


def test_paths_allow_explicit_local_override(tmp_path: Path) -> None:
    paths = resolve_app_paths(env={"UICMP_DATA_DIR": str(tmp_path / "appdata")})
    assert paths.root == (tmp_path / "appdata").resolve()


def test_database_initializes_wal_foreign_keys_and_schema_version(tmp_path: Path) -> None:
    engine = build_engine(tmp_path / "data.sqlite3")
    initialize_database(engine)
    with engine.connect() as connection:
        assert connection.exec_driver_sql("PRAGMA foreign_keys").scalar_one() == 1
        assert connection.exec_driver_sql("PRAGMA journal_mode").scalar_one().lower() == "wal"
        assert connection.execute(text("SELECT MAX(version) FROM schema_version")).scalar_one() == 1
    engine.dispose()


def test_audit_and_local_event_tables_are_append_only(tmp_path: Path) -> None:
    engine = build_engine(tmp_path / "append-only.sqlite3")
    initialize_database(engine)
    sessions = make_session_factory(engine)
    with sessions.begin() as session:
        session.add(AuditEvent(
            occurred_at=__import__("datetime").datetime.now(__import__("datetime").timezone.utc),
            actor_id="actor-1", event_type="test", payload_json="{}", event_hash="hash-1",
        ))
        session.add(LocalEvent(
            occurred_at=__import__("datetime").datetime.now(__import__("datetime").timezone.utc),
            aggregate_type="credential", aggregate_id="credential-1", event_type="created",
            payload_json="{}", idempotency_key="test-event-1",
        ))
    with engine.begin() as connection:
        with pytest.raises(IntegrityError):
            connection.execute(text("UPDATE audit_events SET event_type='tampered'"))
        with pytest.raises(IntegrityError):
            connection.execute(text("DELETE FROM local_events"))
    engine.dispose()


def test_busy_timeout_is_bounded() -> None:
    with pytest.raises(ValueError):
        build_engine(":memory:", busy_timeout_ms=50)
