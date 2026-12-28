"""Credential issuance and lifecycle rules for the offline identity platform."""
from __future__ import annotations

import json
from datetime import date, datetime, timezone
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from .database import (
    Credential,
    CredentialType,
    CredentialVersion,
    Entity,
    TemplateVersion,
    append_audit_event,
    require_permission,
)
from .integrity import create_credential_snapshot


TERMINAL_STATES = {"revoked", "replaced", "expired"}
ALLOWED_TRANSITIONS: dict[str, set[str]] = {
    "active": {"lost", "damaged", "revoked", "expired", "replaced"},
    "lost": {"revoked", "replaced"},
    "damaged": {"revoked", "replaced"},
}


def issue_credential(
    session: Session,
    *,
    actor_id: str,
    entity_id: str,
    credential_type_id: str,
    template_version_id: str,
    card_number: str,
    issue_date: date,
    expiry_date: date,
    data_snapshot: dict[str, object] | None = None,
    asset_hashes: dict[str, str] | None = None,
    render_metadata: dict[str, object] | None = None,
    credential_id: str | None = None,
) -> tuple[Credential, CredentialVersion]:
    """Issue one credential from a certified template and immutable source snapshot.

    The caller owns the transaction. This operation does not render or print files.
    """
    require_permission(session, actor_id, "credential.issue")
    normalized_number = card_number.strip()
    if not normalized_number:
        raise ValueError("card_number is required")
    if expiry_date < issue_date:
        raise ValueError("expiry_date cannot be earlier than issue_date")
    entity = session.get(Entity, entity_id)
    if entity is None or entity.entity_type != "person" or entity.status != "active":
        raise ValueError("An active person identity is required")
    credential_type = session.get(CredentialType, credential_type_id)
    if credential_type is None:
        raise ValueError("Credential type not found")
    template_version = session.get(TemplateVersion, template_version_id)
    if template_version is None or template_version.certification_status != "certified":
        raise ValueError("A certified template version is required")
    if session.execute(
        select(Credential.id).where(Credential.card_number == normalized_number)
    ).first():
        raise ValueError("card_number has already been assigned")
    for asset_name, digest in (asset_hashes or {}).items():
        if len(digest) != 64 or any(char not in "0123456789abcdef" for char in digest.lower()):
            raise ValueError(f"asset hash for {asset_name!r} must be a SHA-256 hex digest")

    resolved_id = credential_id or str(uuid4())
    if session.get(Credential, resolved_id) is not None:
        raise ValueError("credential_id already exists")
    source_data: dict[str, object] = {
        "entity_id": entity.id,
        "display_name": entity.display_name,
        "credential_type_id": credential_type.id,
    }
    if data_snapshot:
        # Reserved identity fields cannot be overridden by caller-supplied data.
        if {"entity_id", "display_name", "credential_type_id"} & set(data_snapshot):
            raise ValueError("data_snapshot cannot override reserved identity fields")
        source_data.update(data_snapshot)
    if session.execute(
        select(Credential.id).where(
            Credential.entity_id == entity_id,
            Credential.credential_type_id == credential_type_id,
            Credential.state == "active",
        )
    ).first():
        raise ValueError("An active credential of this type already exists for this person")

    now = datetime.now(timezone.utc).replace(tzinfo=None)
    credential = Credential(
        id=resolved_id,
        entity_id=entity.id,
        credential_type_id=credential_type.id,
        state="active",
        card_number=normalized_number,
        issue_date=issue_date,
        expiry_date=expiry_date,
    )
    snapshot = create_credential_snapshot({
        "credential_id": resolved_id,
        "version_number": 1,
        "template_version_id": template_version.id,
        "card_number": normalized_number,
        "issue_date": issue_date,
        "expiry_date": expiry_date,
        "data_snapshot": source_data,
        "asset_hashes": asset_hashes or {},
        "render_metadata": render_metadata or {},
    })
    version = CredentialVersion(
        id=str(uuid4()),
        credential_id=resolved_id,
        version_number=1,
        template_version_id=template_version.id,
        card_number_snapshot=normalized_number,
        issue_date_snapshot=issue_date,
        expiry_date_snapshot=expiry_date,
        data_snapshot_json=json.dumps(source_data, ensure_ascii=False, sort_keys=True, separators=(",", ":")),
        asset_hashes_json=json.dumps(asset_hashes or {}, sort_keys=True, separators=(",", ":")),
        render_metadata_json=json.dumps(render_metadata or {}, sort_keys=True, separators=(",", ":")),
        snapshot_hash=str(snapshot["snapshot_hash"]),
        generated_at=now,
        generated_by=actor_id,
    )
    session.add(credential)
    session.flush()
    session.add(version)
    session.flush()
    credential.current_version_id = version.id
    append_audit_event(
        session,
        actor_id=actor_id,
        event_type="credential.issued",
        payload={
            "credential_id": resolved_id,
            "credential_version_id": version.id,
            "card_number": normalized_number,
            "template_version_id": template_version.id,
            "snapshot_hash": version.snapshot_hash,
        },
    )
    return credential, version


def transition_credential(
    session: Session,
    *,
    actor_id: str,
    credential_id: str,
    target_state: str,
    reason: str,
    replacement_credential_id: str | None = None,
) -> Credential:
    """Apply a controlled lifecycle transition; preserve card number and versions."""
    normalized_reason = reason.strip()
    if not normalized_reason:
        raise ValueError("A lifecycle reason is required")
    if target_state not in {"active", "lost", "damaged", "revoked", "expired", "replaced"}:
        raise ValueError("Unsupported target credential state")
    require_permission(session, actor_id, "credential.lifecycle.manage")
    credential = session.execute(
        select(Credential).where(Credential.id == credential_id).with_for_update()
    ).scalar_one_or_none()
    if credential is None:
        raise LookupError("Credential not found")
    allowed = ALLOWED_TRANSITIONS.get(credential.state, set())
    if target_state not in allowed:
        raise ValueError(f"Credential cannot transition from {credential.state} to {target_state}")
    if target_state == "expired" and (
        credential.expiry_date is None or credential.expiry_date > datetime.now(timezone.utc).date()
    ):
        raise ValueError("Credential cannot be marked expired before its expiry date")
    if target_state == "replaced":
        if not replacement_credential_id:
            raise ValueError("replacement_credential_id is required for a replaced credential")
        replacement = session.get(Credential, replacement_credential_id)
        if (
            replacement is None
            or replacement.id == credential.id
            or replacement.entity_id != credential.entity_id
            or replacement.credential_type_id != credential.credential_type_id
            or replacement.state != "active"
            or replacement.card_number == credential.card_number
        ):
            raise ValueError("A distinct active replacement credential for the same person and type is required")
    elif replacement_credential_id is not None:
        raise ValueError("replacement_credential_id is only valid for the replaced state")
    old_state = credential.state
    credential.state = target_state
    append_audit_event(
        session,
        actor_id=actor_id,
        event_type="credential.lifecycle.changed",
        payload={
            "credential_id": credential.id,
            "from_state": old_state,
            "to_state": target_state,
            "reason": normalized_reason,
            "card_number": credential.card_number,
            "replacement_credential_id": replacement_credential_id,
        },
    )
    return credential
