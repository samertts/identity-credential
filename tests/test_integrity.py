from datetime import date, datetime, timezone

from uicmp.infrastructure.integrity import (
    audit_event_hash,
    create_credential_snapshot,
    verify_audit_chain,
    verify_credential_snapshot,
)


def test_credential_snapshot_hash_is_deterministic_and_detects_tampering() -> None:
    fields = {
        "credential_id": "credential-1",
        "version_number": 1,
        "template_version_id": "template-v1",
        "card_number": "BHL-000001",
        "issue_date": date(2026, 12, 28),
        "expiry_date": date(2027, 12, 31),
        "data_snapshot": {"name": "موظف تجريبي", "department": "المختبر"},
    }
    first = create_credential_snapshot(fields)
    second = create_credential_snapshot(fields)
    assert first == second
    assert verify_credential_snapshot(first)
    tampered = {**first, "data_snapshot": {"name": "بيانات معدلة"}}
    assert not verify_credential_snapshot(tampered)


def test_snapshot_rejects_missing_fields_and_caller_supplied_hash() -> None:
    import pytest

    with pytest.raises(ValueError):
        create_credential_snapshot({"credential_id": "x"})
    with pytest.raises(ValueError):
        create_credential_snapshot({
            "credential_id": "x",
            "version_number": 1,
            "template_version_id": "t1",
            "card_number": "1",
            "issue_date": "2026-01-01",
            "expiry_date": "2027-01-01",
            "data_snapshot": {},
            "snapshot_hash": "forged",
        })


def test_audit_chain_verifies_and_detects_reordering_or_tampering() -> None:
    occurred = datetime(2026, 12, 28, 10, 0, tzinfo=timezone.utc)
    first_hash = audit_event_hash(
        previous_hash=None,
        event_id="event-1",
        occurred_at=occurred,
        actor_id="operator-1",
        event_type="credential.created",
        payload_json='{"credential_id":"c1"}',
    )
    first = {
        "id": "event-1",
        "occurred_at": occurred,
        "actor_id": "operator-1",
        "event_type": "credential.created",
        "payload_json": '{"credential_id":"c1"}',
        "previous_hash": None,
        "event_hash": first_hash,
    }
    second_hash = audit_event_hash(
        previous_hash=first_hash,
        event_id="event-2",
        occurred_at=occurred,
        actor_id="operator-1",
        event_type="credential.approved",
        payload_json='{"credential_id":"c1"}',
    )
    second = {
        "id": "event-2",
        "occurred_at": occurred,
        "actor_id": "operator-1",
        "event_type": "credential.approved",
        "payload_json": '{"credential_id":"c1"}',
        "previous_hash": first_hash,
        "event_hash": second_hash,
    }
    assert verify_audit_chain([first, second])
    assert not verify_audit_chain([second, first])
    altered = {**second, "payload_json": '{"credential_id":"c2"}'}
    assert not verify_audit_chain([first, altered])
