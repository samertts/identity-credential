"""Repository boundaries for identity, organization, department, and membership aggregates."""
from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Any
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from .database import Department, Entity, Membership, Organization, PersonProfile, append_audit_event


class SqlAlchemyUnitOfWork:
    """Own one transaction and keep sessions out of UI code."""

    def __init__(self, session_factory: sessionmaker) -> None:
        self._session_factory = session_factory
        self.session: Session | None = None

    def __enter__(self) -> "SqlAlchemyUnitOfWork":
        self.session = self._session_factory()
        return self

    def __exit__(self, exc_type: Any, exc: Any, traceback: Any) -> bool:
        if self.session is None:
            return False
        try:
            if exc_type is None:
                self.session.commit()
            else:
                self.session.rollback()
        finally:
            self.session.close()
            self.session = None
        return False


class IdentityRepository:
    """Create and retrieve person identity aggregates without physical deletion."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def create_person(
        self,
        *,
        actor_id: str,
        given_name: str,
        family_name: str,
        middle_name: str | None = None,
        preferred_name: str | None = None,
        phone: str | None = None,
        email: str | None = None,
        date_of_birth: date | None = None,
        entity_id: str | None = None,
    ) -> tuple[Entity, PersonProfile]:
        given = given_name.strip()
        family = family_name.strip()
        if not given or not family:
            raise ValueError("given_name and family_name are required")
        resolved_id = entity_id or str(uuid4())
        display_name = " ".join(part for part in (given, middle_name, family) if part)
        now = datetime.now(timezone.utc)
        entity = Entity(
            id=resolved_id,
            entity_type="person",
            display_name=display_name,
            status="active",
            created_by=actor_id,
            updated_by=actor_id,
            created_at=now,
            updated_at=now,
        )
        profile = PersonProfile(
            id=str(uuid4()),
            entity_id=resolved_id,
            given_name=given,
            middle_name=middle_name.strip() if middle_name and middle_name.strip() else None,
            family_name=family,
            preferred_name=preferred_name,
            date_of_birth=date_of_birth,
            phone=phone,
            email=email,
        )
        self._session.add_all([entity, profile])
        self._session.flush()
        append_audit_event(
            self._session,
            actor_id=actor_id,
            event_type="identity.person.created",
            payload={"entity_id": resolved_id, "display_name": display_name},
        )
        return entity, profile

    def get_person(self, entity_id: str) -> tuple[Entity, PersonProfile] | None:
        entity = self._session.get(Entity, entity_id)
        if entity is None or entity.entity_type != "person":
            return None
        profile = self._session.execute(
            select(PersonProfile).where(PersonProfile.entity_id == entity_id)
        ).scalar_one_or_none()
        if profile is None:
            return None
        return entity, profile


class OrganizationRepository:
    """Manage organization and department hierarchy."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def create_organization(
        self, *, actor_id: str, code: str, name: str, legal_name: str | None = None
    ) -> Organization:
        normalized_code = code.strip().upper()
        normalized_name = name.strip()
        if not normalized_code or not normalized_name:
            raise ValueError("Organization code and name are required")
        entity_id = str(uuid4())
        organization = Organization(
            id=str(uuid4()), entity_id=entity_id, code=normalized_code,
            name=normalized_name, legal_name=legal_name,
        )
        entity = Entity(
            id=entity_id, entity_type="organization", display_name=normalized_name,
            status="active", created_by=actor_id, updated_by=actor_id,
        )
        self._session.add_all([entity, organization])
        self._session.flush()
        append_audit_event(
            self._session, actor_id=actor_id, event_type="organization.created",
            payload={"organization_id": organization.id, "code": normalized_code},
        )
        return organization

    def create_department(
        self,
        *,
        actor_id: str,
        organization_id: str,
        code: str,
        name: str,
        parent_department_id: str | None = None,
    ) -> Department:
        organization = self._session.get(Organization, organization_id)
        if organization is None or organization.status != "active":
            raise ValueError("An active organization is required")
        normalized_code = code.strip().upper()
        normalized_name = name.strip()
        if not normalized_code or not normalized_name:
            raise ValueError("Department code and name are required")
        if parent_department_id:
            parent = self._session.get(Department, parent_department_id)
            if parent is None or parent.organization_id != organization_id:
                raise ValueError("Parent department must belong to the same organization")
        entity_id = str(uuid4())
        department = Department(
            id=str(uuid4()), entity_id=entity_id, organization_id=organization_id,
            parent_department_id=parent_department_id, code=normalized_code,
            name=normalized_name, status="active",
        )
        entity = Entity(
            id=entity_id, entity_type="department", display_name=normalized_name,
            status="active", created_by=actor_id, updated_by=actor_id,
        )
        # Flush the referenced entity first; SQLite enforces the FK immediately.
        self._session.add(entity)
        self._session.flush()
        self._session.add(department)
        self._session.flush()
        append_audit_event(
            self._session, actor_id=actor_id, event_type="organization.department.created",
            payload={"department_id": department.id, "organization_id": organization_id},
        )
        return department


class MembershipRepository:
    """Record a person's time-bounded relationship with an organization."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def create_membership(
        self,
        *,
        actor_id: str,
        person_entity_id: str,
        organization_id: str,
        job_title: str,
        start_date: date,
        employee_number: str | None = None,
        department_id: str | None = None,
        end_date: date | None = None,
        membership_type: str = "employee",
    ) -> Membership:
        if end_date is not None and end_date < start_date:
            raise ValueError("end_date cannot be earlier than start_date")
        person = self._session.get(Entity, person_entity_id)
        organization = self._session.get(Organization, organization_id)
        if person is None or person.entity_type != "person" or person.status != "active":
            raise ValueError("An active person identity is required")
        if organization is None or organization.status != "active":
            raise ValueError("An active organization is required")
        if department_id:
            department = self._session.get(Department, department_id)
            if department is None or department.organization_id != organization_id:
                raise ValueError("Department must belong to the selected organization")
        title = job_title.strip()
        if not title:
            raise ValueError("job_title is required")
        normalized_employee_number = employee_number.strip().upper() if employee_number else None
        if membership_type == "employee" and not normalized_employee_number:
            raise ValueError("employee_number is required for employee memberships")
        if normalized_employee_number and self._session.execute(
            select(Membership.id).where(
                Membership.organization_id == organization_id,
                Membership.employee_number == normalized_employee_number,
            )
        ).first():
            raise ValueError("employee_number is already assigned within this organization")
        membership = Membership(
            id=str(uuid4()), person_entity_id=person_entity_id,
            organization_id=organization_id, department_id=department_id,
            job_title=title, employee_number=normalized_employee_number,
            membership_type=membership_type,
            start_date=start_date, end_date=end_date, status="active",
        )
        self._session.add(membership)
        self._session.flush()
        append_audit_event(
            self._session, actor_id=actor_id, event_type="membership.created",
            payload={
                "membership_id": membership.id,
                "person_entity_id": person_entity_id,
                "organization_id": organization_id,
                "department_id": department_id,
                "job_title": title,
                "employee_number": normalized_employee_number,
            },
        )
        return membership
