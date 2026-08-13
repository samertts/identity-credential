from datetime import datetime, timezone
from uuid import uuid4

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from uicmp.integration.gula_bundle import build_signed_identity_bundle


def _keys():
    private = Ed25519PrivateKey.generate()
    private_pem = private.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    )
    public_pem = private.public_key().public_bytes(
        serialization.Encoding.PEM,
        serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    return private_pem, public_pem


def test_identity_bundle_is_signed_and_verifiable():
    private_pem, public_pem = _keys()
    bundle = build_signed_identity_bundle(
        tenant_id="tenant-1",
        subject_id=uuid4(),
        credential_id=uuid4(),
        credential_version=3,
        credential_state="active",
        actor_id=uuid4(),
        claims={"display_name": "Test User", "role": "laboratory_staff"},
        private_key_pem=private_pem,
        key_id="identity-key-1",
        issued_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
    )

    assert bundle.schema_version == 1
    assert bundle.verify(public_pem) is True
    assert len(bundle.idempotency_key) == 64


def test_tampered_claims_are_rejected():
    private_pem, public_pem = _keys()
    bundle = build_signed_identity_bundle(
        tenant_id="tenant-1",
        subject_id="subject-1",
        credential_id="credential-1",
        credential_version=1,
        credential_state="active",
        actor_id="actor-1",
        claims={"role": "laboratory_staff"},
        private_key_pem=private_pem,
        key_id="identity-key-1",
    )
    tampered = bundle.__class__(**{**bundle.to_dict(), "claims": {"role": "senior_admin"}})

    assert tampered.verify(public_pem) is False
