"""SQLite persistence foundation with identity, audit, credential, and printing schema."""
from __future__ import annotations
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4
from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint, create_engine, event, inspect, select, text
from sqlalchemy.engine import Connection, Engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker
from sqlalchemy.pool import StaticPool

SCHEMA_VERSION = 5

class Base(DeclarativeBase):
    """Base for infrastructure persistence models."""

class SchemaVersion(Base):
    __tablename__ = "schema_version"
    version: Mapped[int] = mapped_column(Integer, primary_key=True)
    applied_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

class AuditChainState(Base):
    __tablename__ = "audit_chain_state"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    sequence: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_hash: Mapped[str | None] = mapped_column(String(64))


class AuditEvent(Base):
    __tablename__ = "audit_events"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    actor_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    event_type: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    payload_json: Mapped[str] = mapped_column(Text, nullable=False)
    previous_hash: Mapped[str | None] = mapped_column(String(64))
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

class Entity(Base):
    __tablename__ = "entities"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    entity_type: Mapped[str] = mapped_column(String(30), nullable=False)
    display_name: Mapped[str] = mapped_column(String(240), nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="active")
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    created_by: Mapped[str | None] = mapped_column(String(36))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    updated_by: Mapped[str | None] = mapped_column(String(36))
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    archived_by: Mapped[str | None] = mapped_column(String(36))
    integrity_hash: Mapped[str | None] = mapped_column(String(64))


class PersonProfile(Base):
    __tablename__ = "person_profiles"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    entity_id: Mapped[str] = mapped_column(ForeignKey("entities.id"), nullable=False, unique=True)
    given_name: Mapped[str] = mapped_column(String(100), nullable=False)
    middle_name: Mapped[str | None] = mapped_column(String(100))
    family_name: Mapped[str] = mapped_column(String(100), nullable=False)
    preferred_name: Mapped[str | None] = mapped_column(String(120))
    date_of_birth: Mapped[date | None] = mapped_column(Date)
    phone: Mapped[str | None] = mapped_column(String(40))
    email: Mapped[str | None] = mapped_column(String(254))
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    integrity_hash: Mapped[str | None] = mapped_column(String(64))


class Organization(Base):
    __tablename__ = "organizations"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    entity_id: Mapped[str] = mapped_column(ForeignKey("entities.id"), nullable=False, unique=True)
    code: Mapped[str] = mapped_column(String(80), nullable=False, unique=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    legal_name: Mapped[str | None] = mapped_column(String(240))
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="active")
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    integrity_hash: Mapped[str | None] = mapped_column(String(64))


class Department(Base):
    __tablename__ = "departments"
    __table_args__ = (UniqueConstraint("organization_id", "code"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    entity_id: Mapped[str] = mapped_column(ForeignKey("entities.id"), nullable=False, unique=True)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    parent_department_id: Mapped[str | None] = mapped_column(ForeignKey("departments.id"))
    code: Mapped[str] = mapped_column(String(80), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="active")
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    integrity_hash: Mapped[str | None] = mapped_column(String(64))


class Membership(Base):
    __tablename__ = "memberships"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    person_entity_id: Mapped[str] = mapped_column(ForeignKey("entities.id"), nullable=False)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    department_id: Mapped[str | None] = mapped_column(ForeignKey("departments.id"))
    job_title: Mapped[str] = mapped_column(String(160), nullable=False)
    employee_number: Mapped[str | None] = mapped_column(String(80), nullable=True)
    membership_type: Mapped[str] = mapped_column(String(60), nullable=False, default="employee")
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="active")
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    integrity_hash: Mapped[str | None] = mapped_column(String(64))

class CredentialType(Base):
    __tablename__ = "credential_types"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    code: Mapped[str] = mapped_column(String(80), nullable=False, unique=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    validity_policy_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")

class Template(Base):
    __tablename__ = "templates"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    category: Mapped[str] = mapped_column(String(80), nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="draft")

class TemplateVersion(Base):
    __tablename__ = "template_versions"
    __table_args__ = (UniqueConstraint("template_id", "version_number"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    template_id: Mapped[str] = mapped_column(ForeignKey("templates.id"), nullable=False)
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    layout_json: Mapped[str] = mapped_column(Text, nullable=False)
    certification_status: Mapped[str] = mapped_column(String(30), nullable=False, default="draft")
    certification_hash: Mapped[str | None] = mapped_column(String(64))

class Credential(Base):
    __tablename__ = "credentials"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    entity_id: Mapped[str] = mapped_column(ForeignKey("entities.id"), nullable=False)
    credential_type_id: Mapped[str] = mapped_column(ForeignKey("credential_types.id"), nullable=False)
    state: Mapped[str] = mapped_column(String(30), nullable=False, default="draft")
    current_version_id: Mapped[str | None] = mapped_column(ForeignKey("credential_versions.id"))
    card_number: Mapped[str | None] = mapped_column(String(80), unique=True)
    issue_date: Mapped[date | None] = mapped_column(Date)
    expiry_date: Mapped[date | None] = mapped_column(Date)

class CredentialVersion(Base):
    """Immutable issuance snapshot; never reconstruct history from mutable parent fields."""
    __tablename__ = "credential_versions"
    __table_args__ = (UniqueConstraint("credential_id", "version_number"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    credential_id: Mapped[str] = mapped_column(ForeignKey("credentials.id"), nullable=False)
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    template_version_id: Mapped[str] = mapped_column(ForeignKey("template_versions.id"), nullable=False)
    card_number_snapshot: Mapped[str] = mapped_column(String(80), nullable=False)
    issue_date_snapshot: Mapped[date] = mapped_column(Date, nullable=False)
    expiry_date_snapshot: Mapped[date] = mapped_column(Date, nullable=False)
    data_snapshot_json: Mapped[str] = mapped_column(Text, nullable=False)
    asset_hashes_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    render_metadata_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    snapshot_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    generated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    generated_by: Mapped[str] = mapped_column(String(36), nullable=False)

class PrinterProfile(Base):
    """Versioned printer configuration. Changes create a new profile version."""
    __tablename__ = "printer_profiles"
    __table_args__ = (UniqueConstraint("profile_key", "version"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    profile_key: Mapped[str] = mapped_column(String(80), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    printer_name: Mapped[str] = mapped_column(String(240), nullable=False)
    media_type: Mapped[str] = mapped_column(String(30), nullable=False)
    dpi: Mapped[int] = mapped_column(Integer, nullable=False)
    orientation: Mapped[str] = mapped_column(String(20), nullable=False)
    duplex: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    color_mode: Mapped[str] = mapped_column(String(30), nullable=False)
    calibration_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="active")

class User(Base):
    __tablename__ = "users"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    username: Mapped[str] = mapped_column(String(100), nullable=False, unique=True)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="active")

class Role(Base):
    __tablename__ = "roles"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    code: Mapped[str] = mapped_column(String(80), nullable=False, unique=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)

class Permission(Base):
    __tablename__ = "permissions"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    code: Mapped[str] = mapped_column(String(160), nullable=False, unique=True)
    description: Mapped[str] = mapped_column(String(240), nullable=False, default="")

class UserRole(Base):
    __tablename__ = "user_roles"
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), primary_key=True)
    role_id: Mapped[str] = mapped_column(ForeignKey("roles.id"), primary_key=True)

class RolePermission(Base):
    __tablename__ = "role_permissions"
    role_id: Mapped[str] = mapped_column(ForeignKey("roles.id"), primary_key=True)
    permission_id: Mapped[str] = mapped_column(ForeignKey("permissions.id"), primary_key=True)

class PrintJobItem(Base):
    __tablename__ = "print_job_items"
    __table_args__ = (UniqueConstraint("print_job_id", "sequence_number"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    print_job_id: Mapped[str] = mapped_column(ForeignKey("print_jobs.id"), nullable=False)
    credential_version_id: Mapped[str] = mapped_column(ForeignKey("credential_versions.id"), nullable=False)
    sequence_number: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="pending")
    reprint_reason: Mapped[str | None] = mapped_column(Text)


class PrintJob(Base):
    __tablename__ = "print_jobs"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    credential_version_id: Mapped[str | None] = mapped_column(ForeignKey("credential_versions.id"))
    printer_profile_id: Mapped[str] = mapped_column(ForeignKey("printer_profiles.id"), nullable=False)
    job_type: Mapped[str] = mapped_column(String(30), nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="pending")
    requested_by: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    failure_reason: Mapped[str | None] = mapped_column(Text)

def build_engine(database_path: Path | str, *, busy_timeout_ms: int = 5000) -> Engine:
    """Create a local SQLite engine with FK enforcement and WAL durability."""
    if busy_timeout_ms < 100 or busy_timeout_ms > 60000:
        raise ValueError("busy_timeout_ms must be between 100 and 60000")
    raw_path = str(database_path)
    if raw_path == ":memory:":
        engine = create_engine("sqlite+pysqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    else:
        path = Path(database_path).expanduser().resolve()
        path.parent.mkdir(parents=True, exist_ok=True)
        engine = create_engine(f"sqlite+pysqlite:///{path.as_posix()}", connect_args={"check_same_thread": False, "timeout": busy_timeout_ms / 1000})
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

def _install_append_only_triggers(connection: Connection) -> None:
    for table in ("audit_events", "local_events", "credential_versions", "printer_profiles"):
        connection.exec_driver_sql(f"CREATE TRIGGER IF NOT EXISTS trg_{table}_no_update BEFORE UPDATE ON {table} BEGIN SELECT RAISE(ABORT, 'append-only table'); END")
        connection.exec_driver_sql(f"CREATE TRIGGER IF NOT EXISTS trg_{table}_no_delete BEFORE DELETE ON {table} BEGIN SELECT RAISE(ABORT, 'append-only table'); END")
    # Draft template versions remain editable. The transition away from draft is allowed;
    # once certified/published/used, every subsequent mutation is blocked.
    connection.exec_driver_sql("DROP TRIGGER IF EXISTS trg_template_versions_no_update")
    connection.exec_driver_sql(
        "CREATE TRIGGER trg_template_versions_no_update BEFORE UPDATE ON template_versions "
        "WHEN OLD.certification_status <> 'draft' "
        "BEGIN SELECT RAISE(ABORT, 'certified template version is immutable'); END"
    )
    connection.exec_driver_sql(
        "CREATE TRIGGER IF NOT EXISTS trg_template_versions_no_delete BEFORE DELETE ON template_versions "
        "BEGIN SELECT RAISE(ABORT, 'template versions cannot be physically deleted'); END"
    )

def initialize_database(engine: Engine) -> None:
    """Initialize a new database or apply supported additive schema migrations."""
    with engine.begin() as connection:
        has_registry = inspect(connection).has_table("schema_version")
        current = connection.execute(text("SELECT MAX(version) FROM schema_version")).scalar_one_or_none() if has_registry else None
        if current is not None and current > SCHEMA_VERSION:
            raise RuntimeError(f"Database schema {current} is newer than supported schema {SCHEMA_VERSION}.")
        if current not in (None, 1, 2, 3, 4, SCHEMA_VERSION):
            raise RuntimeError(f"No migration path exists from database schema {current}.")
        Base.metadata.create_all(connection)
        # V4 adds lifecycle columns to the original V3 entities table.
        entity_columns = {column["name"] for column in inspect(connection).get_columns("entities")}
        entity_additions = {
            "version": "INTEGER NOT NULL DEFAULT 1",
            "created_at": "DATETIME",
            "created_by": "VARCHAR(36)",
            "updated_at": "DATETIME",
            "updated_by": "VARCHAR(36)",
            "archived_at": "DATETIME",
            "archived_by": "VARCHAR(36)",
            "integrity_hash": "VARCHAR(64)",
        }
        for column_name, column_type in entity_additions.items():
            if column_name not in entity_columns:
                connection.exec_driver_sql(
                    f"ALTER TABLE entities ADD COLUMN {column_name} {column_type}"
                )
        # V5 adds institution-scoped employee numbers to memberships.
        membership_columns = {column["name"] for column in inspect(connection).get_columns("memberships")}
        if "employee_number" not in membership_columns:
            connection.exec_driver_sql(
                "ALTER TABLE memberships ADD COLUMN employee_number VARCHAR(80)"
            )
        connection.exec_driver_sql(
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_membership_org_employee_number "
            "ON memberships(organization_id, employee_number) "
            "WHERE employee_number IS NOT NULL"
        )
        migration_timestamp = datetime.now(timezone.utc).replace(tzinfo=None).isoformat(sep=" ")
        connection.execute(
            text("UPDATE entities SET created_at = COALESCE(created_at, :stamp), "
                 "updated_at = COALESCE(updated_at, :stamp)"),
            {"stamp": migration_timestamp},
        )
        if current != SCHEMA_VERSION:
            connection.execute(text("INSERT INTO schema_version(version, applied_at) VALUES (:version, :applied_at)"),
                               {"version": SCHEMA_VERSION, "applied_at": datetime.now(timezone.utc)})
        connection.execute(
            text("INSERT OR IGNORE INTO audit_chain_state(id, sequence, last_hash) VALUES (1, 0, NULL)")
        )
        _install_append_only_triggers(connection)

def make_session_factory(engine: Engine) -> sessionmaker:
    """Return short-lived, non-expiring SQLAlchemy sessions."""
    return sessionmaker(bind=engine, expire_on_commit=False, autoflush=False)

def user_has_permission(session: Any, user_id: str, permission_code: str) -> bool:
    """Check an atomic permission through user-role-role-permission assignments."""
    statement = (select(Permission.id).join(RolePermission, RolePermission.permission_id == Permission.id)
                 .join(UserRole, UserRole.role_id == RolePermission.role_id)
                 .join(User, User.id == UserRole.user_id)
                 .where(UserRole.user_id == user_id, User.status == "active",
                        Permission.code == permission_code).limit(1))
    return session.execute(statement).first() is not None

def require_permission(session: Any, user_id: str, permission_code: str) -> None:
    """Fail closed when the actor lacks the requested permission."""
    if not user_has_permission(session, user_id, permission_code):
        raise PermissionError(f"Missing required permission: {permission_code}")


def append_audit_event(
    session: Any,
    *,
    actor_id: str,
    event_type: str,
    payload: dict[str, Any],
) -> AuditEvent:
    """Append a hash-linked audit event; serialize writers through the singleton state row."""
    import json
    from .integrity import audit_event_hash, canonical_json

    # This write obtains SQLite's writer reservation before reading the previous hash.
    updated = session.execute(
        text("UPDATE audit_chain_state SET sequence = sequence + 1 WHERE id = 1")
    )
    if updated.rowcount != 1:
        raise RuntimeError("Audit chain state is missing; initialize the database first.")
    state = session.execute(
        select(AuditChainState).where(AuditChainState.id == 1).with_for_update()
    ).scalar_one()
    event_id = str(uuid4())
    occurred_at = datetime.now(timezone.utc).replace(tzinfo=None)
    payload_json = canonical_json(payload)
    digest = audit_event_hash(
        previous_hash=state.last_hash,
        event_id=event_id,
        occurred_at=occurred_at,
        actor_id=actor_id,
        event_type=event_type,
        payload_json=payload_json,
    )
    record = AuditEvent(
        id=event_id,
        occurred_at=occurred_at,
        actor_id=actor_id,
        event_type=event_type,
        payload_json=payload_json,
        previous_hash=state.last_hash,
        event_hash=digest,
    )
    session.add(record)
    session.flush()
    state.last_hash = digest
    return record


def release_print_job(session: Any, *, actor_id: str, job_id: str, reason: str) -> PrintJob:
    """Release a pending/held print job only with permission and an audit event."""
    require_permission(session, actor_id, "printing.job.release")
    normalized_reason = reason.strip()
    if not normalized_reason:
        raise ValueError("A release reason is required.")
    job = session.execute(
        select(PrintJob).where(PrintJob.id == job_id).with_for_update()
    ).scalar_one_or_none()
    if job is None:
        raise LookupError("Print job not found.")
    if job.status not in {"pending", "held"}:
        raise ValueError(f"Print job cannot be released from state: {job.status}")
    old_status = job.status
    job.status = "ready"
    append_audit_event(
        session,
        actor_id=actor_id,
        event_type="printing.job.released",
        payload={
            "job_id": job.id,
            "from_status": old_status,
            "to_status": "ready",
            "reason": normalized_reason,
        },
    )
    return job
