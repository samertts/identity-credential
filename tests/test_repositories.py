from datetime import date

import pytest
from sqlalchemy import text

from uicmp.infrastructure.database import build_engine, initialize_database, make_session_factory
from uicmp.infrastructure.repositories import (
    IdentityRepository,
    MembershipRepository,
    OrganizationRepository,
    SqlAlchemyUnitOfWork,
)


def test_person_organization_department_and_membership_workflow() -> None:
    engine = build_engine(":memory:")
    initialize_database(engine)
    sessions = make_session_factory(engine)
    with SqlAlchemyUnitOfWork(sessions) as uow:
        assert uow.session is not None
        identity = IdentityRepository(uow.session)
        organizations = OrganizationRepository(uow.session)
        memberships = MembershipRepository(uow.session)
        person, profile = identity.create_person(
            actor_id="admin-1",
            given_name="سارة",
            middle_name="علي",
            family_name="حسن",
            phone="07xxxxxxxxx",
        )
        org = organizations.create_organization(
            actor_id="admin-1", code="BAB-HEALTH", name="دائرة صحة بابل"
        )
        department = organizations.create_department(
            actor_id="admin-1", organization_id=org.id,
            code="LAB", name="المختبرات",
        )
        membership = memberships.create_membership(
            actor_id="admin-1", person_entity_id=person.id,
            organization_id=org.id, department_id=department.id,
            job_title="تقني مختبر", employee_number="BAB-001", start_date=date(2026, 1, 1),
        )
        assert profile.entity_id == person.id
        assert membership.department_id == department.id
    with sessions() as session:
        person_result = IdentityRepository(session).get_person(person.id)
        assert person_result is not None
        assert person_result[0].display_name == "سارة علي حسن"
        assert session.execute(text("SELECT COUNT(*) FROM audit_events")).scalar_one() == 4
    engine.dispose()


def test_membership_rejects_cross_organization_department_and_invalid_dates() -> None:
    engine = build_engine(":memory:")
    initialize_database(engine)
    sessions = make_session_factory(engine)
    with SqlAlchemyUnitOfWork(sessions) as uow:
        assert uow.session is not None
        identity = IdentityRepository(uow.session)
        organizations = OrganizationRepository(uow.session)
        memberships = MembershipRepository(uow.session)
        person, _ = identity.create_person(actor_id="a1", given_name="Ali", family_name="Hassan")
        first = organizations.create_organization(actor_id="a1", code="ORG-A", name="Org A")
        second = organizations.create_organization(actor_id="a1", code="ORG-B", name="Org B")
        dept = organizations.create_department(
            actor_id="a1", organization_id=first.id, code="D1", name="Department 1"
        )
        with pytest.raises(ValueError):
            memberships.create_membership(
                actor_id="a1", person_entity_id=person.id, organization_id=second.id,
                department_id=dept.id, job_title="Technician", start_date=date(2026, 2, 1),
            )
        with pytest.raises(ValueError):
            memberships.create_membership(
                actor_id="a1", person_entity_id=person.id, organization_id=first.id,
                job_title="Technician", start_date=date(2026, 2, 1), end_date=date(2026, 1, 1),
            )
    engine.dispose()


def test_unit_of_work_rolls_back_failed_transaction() -> None:
    engine = build_engine(":memory:")
    initialize_database(engine)
    sessions = make_session_factory(engine)
    with pytest.raises(RuntimeError):
        with SqlAlchemyUnitOfWork(sessions) as uow:
            assert uow.session is not None
            IdentityRepository(uow.session).create_person(
                actor_id="a1", given_name="Rollback", family_name="Person"
            )
            raise RuntimeError("force rollback")
    with sessions() as session:
        assert session.execute(text("SELECT COUNT(*) FROM entities")).scalar_one() == 0
        assert session.execute(text("SELECT COUNT(*) FROM audit_events")).scalar_one() == 0
    engine.dispose()


def test_v3_entities_table_is_upgraded_without_losing_rows(tmp_path) -> None:
    engine = build_engine(tmp_path / "v3.sqlite3")
    with engine.begin() as connection:
        connection.execute(text(
            "CREATE TABLE schema_version (version INTEGER PRIMARY KEY, applied_at DATETIME NOT NULL)"
        ))
        connection.execute(text(
            "INSERT INTO schema_version(version, applied_at) VALUES (3, '2026-12-28T00:00:00')"
        ))
        connection.execute(text(
            "CREATE TABLE entities (id VARCHAR(36) PRIMARY KEY, entity_type VARCHAR(30) NOT NULL, "
            "display_name VARCHAR(240) NOT NULL, status VARCHAR(30) NOT NULL)"
        ))
        connection.execute(text(
            "INSERT INTO entities(id, entity_type, display_name, status) "
            "VALUES ('legacy-person', 'person', 'Legacy Person', 'active')"
        ))
    initialize_database(engine)
    with engine.connect() as connection:
        assert connection.execute(text("SELECT MAX(version) FROM schema_version")).scalar_one() == 5
        row = connection.execute(text(
            "SELECT id, display_name, version, created_at, updated_at FROM entities WHERE id='legacy-person'"
        )).one()
        assert row.id == "legacy-person"
        assert row.display_name == "Legacy Person"
        assert row.version == 1
        assert row.created_at is not None
        assert row.updated_at is not None
    engine.dispose()


def test_employee_number_is_required_and_unique_within_organization() -> None:
    engine = build_engine(":memory:")
    initialize_database(engine)
    sessions = make_session_factory(engine)
    with SqlAlchemyUnitOfWork(sessions) as uow:
        assert uow.session is not None
        identity = IdentityRepository(uow.session)
        organizations = OrganizationRepository(uow.session)
        memberships = MembershipRepository(uow.session)
        first_person, _ = identity.create_person(
            actor_id="a1", given_name="First", family_name="Person"
        )
        second_person, _ = identity.create_person(
            actor_id="a1", given_name="Second", family_name="Person"
        )
        org = organizations.create_organization(
            actor_id="a1", code="BAB-STAFF", name="Babylon Health"
        )
        with pytest.raises(ValueError, match="employee_number is required"):
            memberships.create_membership(
                actor_id="a1", person_entity_id=first_person.id,
                organization_id=org.id, job_title="Technician",
                start_date=date(2026, 1, 1),
            )
        memberships.create_membership(
            actor_id="a1", person_entity_id=first_person.id,
            organization_id=org.id, job_title="Technician",
            employee_number="BAB-100", start_date=date(2026, 1, 1),
        )
        with pytest.raises(ValueError, match="already assigned"):
            memberships.create_membership(
                actor_id="a1", person_entity_id=second_person.id,
                organization_id=org.id, job_title="Technician",
                employee_number="bab-100", start_date=date(2026, 1, 1),
            )
    engine.dispose()


def test_v4_memberships_upgrade_to_v5_without_losing_employee_records(tmp_path) -> None:
    engine = build_engine(tmp_path / "v4.sqlite3")
    with engine.begin() as connection:
        connection.execute(text(
            "CREATE TABLE schema_version (version INTEGER PRIMARY KEY, applied_at DATETIME NOT NULL)"
        ))
        connection.execute(text(
            "INSERT INTO schema_version(version, applied_at) VALUES (4, '2026-12-28T00:00:00')"
        ))
        connection.execute(text(
            "CREATE TABLE memberships (id VARCHAR(36) PRIMARY KEY, person_entity_id VARCHAR(36) NOT NULL, "
            "organization_id VARCHAR(36) NOT NULL, department_id VARCHAR(36), job_title VARCHAR(160) NOT NULL, "
            "membership_type VARCHAR(60) NOT NULL, start_date DATE NOT NULL, end_date DATE, status VARCHAR(30) NOT NULL, "
            "version INTEGER NOT NULL, created_at DATETIME NOT NULL, updated_at DATETIME NOT NULL, "
            "archived_at DATETIME, integrity_hash VARCHAR(64))"
        ))
        connection.execute(text(
            "INSERT INTO memberships(id,person_entity_id,organization_id,job_title,membership_type,start_date,status,"
            "version,created_at,updated_at) VALUES('legacy-membership','p1','o1','Technician','employee',"
            "'2026-01-01','active',1,'2026-01-01','2026-01-01')"
        ))
    initialize_database(engine)
    with engine.connect() as connection:
        assert connection.execute(text("SELECT MAX(version) FROM schema_version")).scalar_one() == 5
        row = connection.execute(text(
            "SELECT id,employee_number FROM memberships WHERE id='legacy-membership'"
        )).one()
        assert row.id == "legacy-membership"
        assert row.employee_number is None
        indexes = {item["name"] for item in __import__("sqlalchemy").inspect(connection).get_indexes("memberships")}
        assert "uq_membership_org_employee_number" in indexes
    engine.dispose()
