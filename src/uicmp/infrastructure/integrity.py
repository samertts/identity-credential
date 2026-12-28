"""Canonical hashing helpers for credential snapshots and audit-chain verification."""
from __future__ import annotations

import hashlib
import hmac
import json
from collections.abc import Iterable, Mapping
from datetime import date, datetime
from typing import Any


def canonical_json(value: Any) -> str:
    """Serialize JSON deterministically; reject NaN/Infinity and unsupported objects."""
    def normalize(item: Any) -> Any:
        if isinstance(item, datetime):
            return item.isoformat()
        if isinstance(item, date):
            return item.isoformat()
        if isinstance(item, Mapping):
            return {str(key): normalize(val) for key, val in item.items()}
        if isinstance(item, (list, tuple)):
            return [normalize(val) for val in item]
        if item is None or isinstance(item, (str, int, float, bool)):
            return item
        raise TypeError(f"Unsupported canonical JSON value: {type(item).__name__}")

    return json.dumps(
        normalize(value),
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )


def sha256_hex(value: str | bytes) -> str:
    """Return a lowercase SHA-256 digest."""
    payload = value.encode("utf-8") if isinstance(value, str) else value
    return hashlib.sha256(payload).hexdigest()


def create_credential_snapshot(fields: Mapping[str, Any]) -> dict[str, Any]:
    """Return a normalized immutable snapshot with its SHA-256 digest."""
    if "snapshot_hash" in fields:
        raise ValueError("snapshot_hash is computed and must not be supplied")
    payload = json.loads(canonical_json(fields))
    required = {
        "credential_id", "version_number", "template_version_id",
        "card_number", "issue_date", "expiry_date", "data_snapshot",
    }
    missing = sorted(required.difference(payload))
    if missing:
        raise ValueError(f"Missing credential snapshot fields: {', '.join(missing)}")
    payload["snapshot_hash"] = sha256_hex(canonical_json(payload))
    return payload


def verify_credential_snapshot(snapshot: Mapping[str, Any]) -> bool:
    """Verify snapshot hash without mutating the supplied mapping."""
    supplied = snapshot.get("snapshot_hash")
    if not isinstance(supplied, str) or len(supplied) != 64:
        return False
    payload = {key: value for key, value in snapshot.items() if key != "snapshot_hash"}
    try:
        expected = sha256_hex(canonical_json(payload))
    except (TypeError, ValueError):
        return False
    return hmac.compare_digest(supplied, expected)


def audit_event_hash(
    *,
    previous_hash: str | None,
    event_id: str,
    occurred_at: datetime | str,
    actor_id: str,
    event_type: str,
    payload_json: str,
) -> str:
    """Hash a single audit event and its predecessor link."""
    try:
        payload = json.loads(payload_json)
    except json.JSONDecodeError as exc:
        raise ValueError("payload_json must contain valid JSON") from exc
    normalized_timestamp: datetime | str = occurred_at
    if isinstance(occurred_at, str):
        try:
            normalized_timestamp = datetime.fromisoformat(occurred_at.replace("Z", "+00:00"))
        except ValueError:
            raise ValueError("occurred_at must be an ISO-compatible datetime")
    material = {
        "previous_hash": previous_hash,
        "event_id": event_id,
        "occurred_at": normalized_timestamp,
        "actor_id": actor_id,
        "event_type": event_type,
        "payload": payload,
    }
    return sha256_hex(canonical_json(material))


def verify_audit_chain(events: Iterable[Mapping[str, Any]]) -> bool:
    """Verify ordered audit events from the genesis event onward."""
    previous_hash: str | None = None
    for item in events:
        if item.get("previous_hash") != previous_hash:
            return False
        try:
            expected = audit_event_hash(
                previous_hash=previous_hash,
                event_id=str(item["id"]),
                occurred_at=item["occurred_at"],
                actor_id=str(item["actor_id"]),
                event_type=str(item["event_type"]),
                payload_json=str(item["payload_json"]),
            )
        except (KeyError, TypeError, ValueError):
            return False
        supplied = item.get("event_hash")
        if not isinstance(supplied, str) or not hmac.compare_digest(supplied, expected):
            return False
        previous_hash = supplied
    return True
