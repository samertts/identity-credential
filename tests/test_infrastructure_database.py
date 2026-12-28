from datetime import datetime, timezone
from pathlib import Path
import pytest
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError
from uicmp.infrastructure.database import (
    AuditEvent, LocalEvent, Permission, Role, RolePermission, User, UserRole, PrinterProfile, PrintJob, append_audit_event, release_print_job,
    build_engine, initialize_database, make_session_factory, require_permission,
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
        assert connection.execute(text("SELECT MAX(version) FROM schema_version")).scalar_one() == 5
        assert {"printer_profiles", "credential_versions", "permissions", "print_job_items", "person_profiles", "organizations", "departments", "memberships"} <= set(inspect(connection).get_table_names())
        assert "employee_number" in {column["name"] for column in inspect(connection).get_columns("memberships")}
        assert "uq_membership_org_employee_number" in {index["name"] for index in inspect(connection).get_indexes("memberships")}
    engine.dispose()

def test_v1_database_upgrades_additively_to_v4(tmp_path: Path) -> None:
    engine = build_engine(tmp_path / "legacy.sqlite3")
    with engine.begin() as connection:
        connection.execute(text("CREATE TABLE schema_version (version INTEGER PRIMARY KEY, applied_at DATETIME NOT NULL)"))
        connection.execute(text("INSERT INTO schema_version(version, applied_at) VALUES (1, '2026-12-28T00:00:00+00:00')"))
        connection.execute(text("CREATE TABLE legacy_marker (id TEXT PRIMARY KEY)"))
        connection.execute(text("INSERT INTO legacy_marker(id) VALUES ('preserve-me')"))
    initialize_database(engine)
    with engine.connect() as connection:
        assert connection.execute(text("SELECT MAX(version) FROM schema_version")).scalar_one() == 5
        assert connection.execute(text("SELECT id FROM legacy_marker")).scalar_one() == "preserve-me"
        assert inspect(connection).has_table("printer_profiles")
    engine.dispose()

def test_new_immutable_tables_reject_update_and_delete(tmp_path: Path) -> None:
    engine = build_engine(tmp_path / "immutable.sqlite3")
    initialize_database(engine)
    with engine.begin() as connection:
        connection.execute(text("INSERT INTO templates(id,name,category,status) VALUES ('t1','Base','staff','draft')"))
        connection.execute(text("INSERT INTO template_versions(id,template_id,version_number,layout_json,certification_status) VALUES ('tv1','t1',1,'{}','draft')"))
        connection.execute(text("INSERT INTO printer_profiles(id,profile_key,version,name,printer_name,media_type,dpi,orientation,duplex,color_mode,calibration_json,status) VALUES ('pp1','pvc-main',1,'PVC Main','Zebra','pvc',300,'portrait',1,'color','{}','active')"))
        # Drafts remain editable; certification is a one-way transition to immutability.
        connection.execute(text("UPDATE template_versions SET layout_json='draft-v2' WHERE id='tv1'"))
        connection.execute(text("UPDATE template_versions SET certification_status='certified' WHERE id='tv1'"))
        with pytest.raises(IntegrityError):
            connection.execute(text("UPDATE template_versions SET layout_json='{}' WHERE id='tv1'"))
        with pytest.raises(IntegrityError):
            connection.execute(text("UPDATE printer_profiles SET dpi=600 WHERE id='pp1'"))
        with pytest.raises(IntegrityError):
            connection.execute(text("DELETE FROM template_versions WHERE id='tv1'"))
    engine.dispose()

def test_print_release_permission_is_not_role_name_based() -> None:
    engine = build_engine(":memory:")
    initialize_database(engine)
    sessions = make_session_factory(engine)
    with sessions.begin() as session:
        session.add_all([User(id="u1", username="operator"), Role(id="r1", code="custom-role", name="Custom Print Desk"),
                         Permission(id="p1", code="printing.job.release", description="Release print jobs")])
        session.flush()
        session.add_all([UserRole(user_id="u1", role_id="r1"), RolePermission(role_id="r1", permission_id="p1")])
    with sessions() as session:
        require_permission(session, "u1", "printing.job.release")
        with pytest.raises(PermissionError):
            require_permission(session, "u1", "printing.job.cancel")
        session.execute(text("UPDATE users SET status='inactive' WHERE id='u1'"))
        with pytest.raises(PermissionError):
            require_permission(session, "u1", "printing.job.release")
    engine.dispose()

def test_audit_and_local_event_tables_are_append_only(tmp_path: Path) -> None:
    engine = build_engine(tmp_path / "append-only.sqlite3")
    initialize_database(engine)
    sessions = make_session_factory(engine)
    now = datetime.now(timezone.utc)
    with sessions.begin() as session:
        session.add(AuditEvent(occurred_at=now, actor_id="actor-1", event_type="test", payload_json="{}", event_hash="hash-1"))
        session.add(LocalEvent(occurred_at=now, aggregate_type="credential", aggregate_id="credential-1", event_type="created", payload_json="{}", idempotency_key="test-event-1"))
    with engine.begin() as connection:
        with pytest.raises(IntegrityError):
            connection.execute(text("UPDATE audit_events SET event_type='tampered'"))
        with pytest.raises(IntegrityError):
            connection.execute(text("DELETE FROM local_events"))
    engine.dispose()

def test_busy_timeout_is_bounded() -> None:
    with pytest.raises(ValueError):
        build_engine(":memory:", busy_timeout_ms=50)


def test_append_audit_event_builds_a_verifiable_hash_chain() -> None:
    from uicmp.infrastructure.integrity import verify_audit_chain

    engine = build_engine(":memory:")
    initialize_database(engine)
    sessions = make_session_factory(engine)
    with sessions.begin() as session:
        first = append_audit_event(session, actor_id="u1", event_type="test.created", payload={"record": "a"})
        second = append_audit_event(session, actor_id="u1", event_type="test.updated", payload={"record": "a"})
        assert second.previous_hash == first.event_hash
    with sessions() as session:
        rows = session.execute(
            text("SELECT id, occurred_at, actor_id, event_type, payload_json, previous_hash, event_hash FROM audit_events ORDER BY occurred_at, id")
        ).mappings().all()
        assert verify_audit_chain(rows)
        tampered = [dict(row) for row in rows]
        tampered[1]["payload_json"] = '{"record":"tampered"}'
        assert not verify_audit_chain(tampered)
    engine.dispose()


def test_print_job_release_requires_permission_and_records_audit() -> None:
    engine = build_engine(":memory:")
    initialize_database(engine)
    sessions = make_session_factory(engine)
    with sessions.begin() as session:
        session.add_all([
            User(id="printer-user", username="printer"),
            Role(id="role-1", code="custom", name="Custom"),
            Permission(id="perm-1", code="printing.job.release", description="Release"),
            PrinterProfile(
                id="profile-1", profile_key="pvc", version=1, name="PVC",
                printer_name="Card Printer", media_type="pvc", dpi=300,
                orientation="portrait", duplex=True, color_mode="color",
                calibration_json="{}", status="active",
            ),
        ])
        session.flush()
        session.add_all([
            UserRole(user_id="printer-user", role_id="role-1"),
            RolePermission(role_id="role-1", permission_id="perm-1"),
            PrintJob(
                id="job-1", credential_version_id=None, printer_profile_id="profile-1",
                job_type="single", status="pending", requested_by="printer-user",
            ),
        ])
    with sessions.begin() as session:
        with pytest.raises(PermissionError):
            release_print_job(session, actor_id="unprivileged", job_id="job-1", reason="test")
    with sessions.begin() as session:
        job = release_print_job(session, actor_id="printer-user", job_id="job-1", reason="Approved batch")
        assert job.status == "ready"
    with sessions() as session:
        assert session.execute(text("SELECT COUNT(*) FROM audit_events WHERE event_type='printing.job.released'")).scalar_one() == 1
    engine.dispose()
