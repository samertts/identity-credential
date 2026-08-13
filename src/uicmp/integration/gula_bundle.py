"""Signed offline identity claims exchanged with the GULA adapter.

The identity application remains offline-only. This module creates a portable,
minimal claims bundle; transport and import are handled by a controlled adapter.
"""

from __future__ import annotations

import base64
import hashlib
import json
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)


@dataclass(frozen=True, slots=True)
class SignedIdentityClaimBundle:
    bundle_id: str
    schema_version: int
    source_service: str
    tenant_id: str
    subject_id: str
    credential_id: str
    credential_version: int
    credential_state: str
    actor_id: str
    issued_at: str
    idempotency_key: str
    claims: dict[str, str]
    signature: str
    key_id: str

    @staticmethod
    def _canonical_document(data: dict[str, Any]) -> bytes:
        unsigned = {key: value for key, value in data.items() if key != "signature"}
        return json.dumps(unsigned, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")

    def unsigned_dict(self) -> dict[str, Any]:
        return {
            "bundle_id": self.bundle_id,
            "schema_version": self.schema_version,
            "source_service": self.source_service,
            "tenant_id": self.tenant_id,
            "subject_id": self.subject_id,
            "credential_id": self.credential_id,
            "credential_version": self.credential_version,
            "credential_state": self.credential_state,
            "actor_id": self.actor_id,
            "issued_at": self.issued_at,
            "idempotency_key": self.idempotency_key,
            "claims": self.claims,
            "key_id": self.key_id,
        }

    def to_dict(self) -> dict[str, Any]:
        data = self.unsigned_dict()
        data["signature"] = self.signature
        return data

    def verify(
        self,
        public_key_pem: bytes,
        *,
        max_age_seconds: int | None = None,
        now: datetime | None = None,
    ) -> bool:
        key = serialization.load_pem_public_key(public_key_pem)
        if not isinstance(key, Ed25519PublicKey):
            raise TypeError("identity bundle requires an Ed25519 public key")
        try:
            key.verify(
                base64.urlsafe_b64decode(self.signature.encode("ascii")),
                self._canonical_document(self.unsigned_dict()),
            )
        except (InvalidSignature, TypeError, ValueError):
            return False

        if max_age_seconds is not None:
            issued_at = datetime.fromisoformat(self.issued_at)
            if issued_at.tzinfo is None or max_age_seconds < 0:
                return False
            reference_time = (now or datetime.now(UTC)).astimezone(UTC)
            if issued_at > reference_time + timedelta(minutes=5):
                return False
            if issued_at < reference_time - timedelta(seconds=max_age_seconds):
                return False
        return True


def build_signed_identity_bundle(
    *,
    tenant_id: str,
    subject_id: UUID | str,
    credential_id: UUID | str,
    credential_version: int,
    credential_state: str,
    actor_id: UUID | str,
    claims: dict[str, str],
    private_key_pem: bytes,
    key_id: str,
    issued_at: datetime | None = None,
    bundle_id: str | None = None,
) -> SignedIdentityClaimBundle:
    if not tenant_id.strip() or not str(subject_id).strip() or not str(credential_id).strip():
        raise ValueError("tenant_id, subject_id, and credential_id are required")
    if credential_version < 1:
        raise ValueError("credential_version must be positive")
    if not key_id.strip():
        raise ValueError("key_id is required")

    timestamp = (issued_at or datetime.now(UTC)).astimezone(UTC)
    if timestamp.tzinfo is None:
        raise ValueError("issued_at must be timezone-aware")
    stable = "|".join((tenant_id, str(subject_id), str(credential_id), str(credential_version), credential_state))
    idempotency_key = hashlib.sha256(stable.encode("utf-8")).hexdigest()
    data = {
        "bundle_id": bundle_id or f"bundle-{uuid4().hex}",
        "schema_version": 1,
        "source_service": "identity-credential",
        "tenant_id": tenant_id,
        "subject_id": str(subject_id),
        "credential_id": str(credential_id),
        "credential_version": credential_version,
        "credential_state": credential_state,
        "actor_id": str(actor_id),
        "issued_at": timestamp.isoformat(),
        "idempotency_key": idempotency_key,
        "claims": dict(sorted(claims.items())),
        "key_id": key_id,
    }
    private_key = serialization.load_pem_private_key(private_key_pem, password=None)
    if not isinstance(private_key, Ed25519PrivateKey):
        raise TypeError("identity bundle requires an Ed25519 private key")
    signature = base64.urlsafe_b64encode(private_key.sign(SignedIdentityClaimBundle._canonical_document(data))).decode("ascii")
    return SignedIdentityClaimBundle(signature=signature, **data)
