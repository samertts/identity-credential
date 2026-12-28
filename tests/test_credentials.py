from datetime import date

import pytest
from sqlalchemy import text

from uicmp.infrastructure.credentials import issue_credential, transition_credential
from uicmp.infrastructure.database import (
    CredentialType, Entity, Permission, Role, RolePermission, Template,
    TemplateVersion, User, UserRole, build_engine, initialize_database,
    make_session_factory,
)


def _credential_fixture():
    engine = build_engine(":memory:")
    initialize_database(engine)
    sessions = make_session_factory(engine)
    with sessions.begin() as session:
        session.add_all([
            User(id="issuer", username="issuer"),
            Role(id="role", code="credential-office", name="Credential Office"),
            Permission(id="issue-perm", code="credential.issue", description="Issue credentials"),
            Permission(id="life-perm", code="credential.lifecycle.manage", description="Manage lifecycle"),
            Entity(id="person", entity_type="person", display_name="سارة علي حسن", status="active"),
            CredentialType(id="type", code="staff-id", name="Staff ID"),
            Template(id="template", name="Approved Staff ID", category="staff", status="certified"),
            TemplateVersion(id="template-v1", template_id="template", version_number=1,
                            layout_json='{"size":"54x86mm"}', certification_status="certified"),
        ])
        session.flush()
        session.add(UserRole(user_id="issuer", role_id="role"))
        session.add_all([
            RolePermission(role_id="role", permission_id="issue-perm"),
            RolePermission(role_id="role", permission_id="life-perm"),
        ])
    return engine, sessions


def test_issue_requires_certified_template_and_creates_verifiable_snapshot():
    engine, sessions = _credential_fixture()
    with sessions.begin() as session:
        credential, version = issue_credential(
            session, actor_id="issuer", entity_id="person", credential_type_id="type",
            template_version_id="template-v1", card_number="BAB-000001",
            issue_date=date(2026, 12, 28), expiry_date=date(2028, 12, 28),
            data_snapshot={"job_title": "تقني مختبر"},
            asset_hashes={"photo": "a" * 64},
        )
        assert credential.state == "active"
        assert credential.current_version_id == version.id
        assert version.version_number == 1
        assert version.snapshot_hash
    with sessions() as session:
        row = session.execute(text(
            "SELECT credential_id, version_number, template_version_id, card_number_snapshot, "
            "issue_date_snapshot, expiry_date_snapshot, data_snapshot_json, asset_hashes_json, "
            "render_metadata_json, snapshot_hash FROM credential_versions"
        )).mappings().one()
        import json
        payload = {
            "credential_id": row["credential_id"],
            "version_number": row["version_number"],
            "template_version_id": row["template_version_id"],
            "card_number": row["card_number_snapshot"],
            "issue_date": row["issue_date_snapshot"].isoformat(),
            "expiry_date": row["expiry_date_snapshot"].isoformat(),
            "data_snapshot": json.loads(row["data_snapshot_json"]),
            "asset_hashes": json.loads(row["asset_hashes_json"]),
            "render_metadata": json.loads(row["render_metadata_json"]),
        }
        # Verify through the canonical snapshot helper's exact persisted field set.
        from uicmp.infrastructure.integrity import create_credential_snapshot
        assert create_credential_snapshot(payload)["snapshot_hash"] == row["snapshot_hash"]
        assert session.execute(text(
            "SELECT COUNT(*) FROM audit_events WHERE event_type='credential.issued'"
        )).scalar_one() == 1
    engine.dispose()


def test_issue_rejects_duplicate_card_number_and_reserved_snapshot_override():
    engine, sessions = _credential_fixture()
    with sessions.begin() as session:
        issue_credential(
            session, actor_id="issuer", entity_id="person", credential_type_id="type",
            template_version_id="template-v1", card_number="BAB-000001",
            issue_date=date(2026, 12, 28), expiry_date=date(2028, 12, 28),
        )
    with sessions.begin() as session:
        with pytest.raises(ValueError, match="already been assigned"):
            issue_credential(
                session, actor_id="issuer", entity_id="person", credential_type_id="type",
                template_version_id="template-v1", card_number="BAB-000001",
                issue_date=date(2026, 12, 28), expiry_date=date(2028, 12, 28),
            )
        with pytest.raises(ValueError, match="reserved identity"):
            issue_credential(
                session, actor_id="issuer", entity_id="person", credential_type_id="type",
                template_version_id="template-v1", card_number="BAB-000002",
                issue_date=date(2026, 12, 28), expiry_date=date(2028, 12, 28),
                data_snapshot={"display_name": "Forged Name"},
            )
        with pytest.raises(ValueError, match="active credential"):
            issue_credential(
                session, actor_id="issuer", entity_id="person", credential_type_id="type",
                template_version_id="template-v1", card_number="BAB-000003",
                issue_date=date(2026, 12, 28), expiry_date=date(2028, 12, 28),
            )
    engine.dispose()


def test_lifecycle_transitions_are_restricted_and_audited():
    engine, sessions = _credential_fixture()
    with sessions.begin() as session:
        credential, _ = issue_credential(
            session, actor_id="issuer", entity_id="person", credential_type_id="type",
            template_version_id="template-v1", card_number="BAB-000001",
            issue_date=date(2026, 12, 28), expiry_date=date(2028, 12, 28),
        )
        credential_id = credential.id
    with sessions.begin() as session:
        lost = transition_credential(
            session, actor_id="issuer", credential_id=credential_id,
            target_state="lost", reason="Reported lost by holder",
        )
        assert lost.state == "lost"
    with sessions.begin() as session:
        replacement, _ = issue_credential(
            session, actor_id="issuer", entity_id="person", credential_type_id="type",
            template_version_id="template-v1", card_number="BAB-000002",
            issue_date=date(2026, 12, 28), expiry_date=date(2028, 12, 28),
        )
        replacement_id = replacement.id
    with sessions.begin() as session:
        replaced = transition_credential(
            session, actor_id="issuer", credential_id=credential_id,
            target_state="replaced", reason="Replacement issued",
            replacement_credential_id=replacement_id,
        )
        assert replaced.state == "replaced"
    with sessions.begin() as session:
        with pytest.raises(ValueError, match="cannot transition"):
            transition_credential(
                session, actor_id="issuer", credential_id=credential_id,
                target_state="active", reason="Invalid reactivation",
            )
    with sessions() as session:
        assert session.execute(text(
            "SELECT COUNT(*) FROM audit_events WHERE event_type='credential.lifecycle.changed'"
        )).scalar_one() == 2
        assert session.execute(text("SELECT COUNT(*) FROM credential_versions")).scalar_one() == 2
    engine.dispose()


def test_lifecycle_rejects_blank_reason():
    engine, sessions = _credential_fixture()
    with sessions.begin() as session:
        credential, _ = issue_credential(
            session, actor_id="issuer", entity_id="person", credential_type_id="type",
            template_version_id="template-v1", card_number="BAB-000001",
            issue_date=date(2026, 12, 28), expiry_date=date(2028, 12, 28),
        )
        credential_id = credential.id
    with sessions.begin() as session:
        with pytest.raises(ValueError, match="reason is required"):
            transition_credential(
                session, actor_id="issuer", credential_id=credential_id,
                target_state="lost", reason="  ",
            )
    engine.dispose()
