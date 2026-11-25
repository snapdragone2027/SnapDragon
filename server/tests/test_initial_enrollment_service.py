from uuid import uuid4

import pytest

from app.security import initial_enrollment_service as service


def test_initial_enrollment_redeems_invite_registers_device_and_stages_encrypted_totp(monkeypatch):
    admin_id = uuid4()
    device_id = uuid4()
    calls = []

    class Admin:
        id = admin_id
        email = "admin@example.com"

    monkeypatch.setattr(service, "hash_password", lambda password: "argon2-hash")
    monkeypatch.setattr(
        service, "redeem_admin_invitation",
        lambda connection, **kwargs: (calls.append(("redeem", kwargs)) or Admin()),
    )
    monkeypatch.setattr(
        service, "register_initial_admin_device",
        lambda connection, **kwargs: (calls.append(("device", kwargs)) or device_id),
    )
    monkeypatch.setattr(service, "generate_totp_secret", lambda: "BASE32SECRET")
    monkeypatch.setattr(
        service, "encrypt_totp_secret",
        lambda **kwargs: (calls.append(("encrypt", kwargs)) or b"e" * 32),
    )
    monkeypatch.setattr(
        service, "save_pending_totp_enrollment",
        lambda connection, **kwargs: (calls.append(("stage", kwargs)) or True),
    )
    monkeypatch.setattr(
        service, "record_admin_audit_event",
        lambda connection, **kwargs: calls.append(("audit", kwargs)),
    )
    monkeypatch.setattr(
        service, "build_totp_provisioning_uri",
        lambda secret, email: f"otpauth://totp/{email}?secret={secret}",
    )

    result = service.begin_initial_admin_enrollment(
        object(),
        invitation_token="sd_inv_once",
        password="correct horse battery staple",
        device_label="Primary phone",
        device_public_key_pem=b"public-pem",
        mfa_encryption_key=b"k" * 32,
        source_ip="192.0.2.1",
    )

    assert result.admin_user_id == admin_id
    assert result.device_id == device_id
    assert "BASE32SECRET" in result.totp_provisioning_uri
    assert calls[0][0] == "redeem"
    assert calls[0][1]["password_hash"] == "argon2-hash"
    assert calls[1][0] == "device"
    assert calls[2][0] == "encrypt"
    assert calls[2][1]["secret"] == "BASE32SECRET"
    assert calls[3][0] == "stage"
    assert calls[3][1]["encrypted_secret"] == b"e" * 32
    assert calls[4][0] == "audit"


def test_invalid_invitation_stops_before_device_or_totp(monkeypatch):
    calls = []
    monkeypatch.setattr(service, "hash_password", lambda password: "argon2-hash")
    monkeypatch.setattr(
        service, "redeem_admin_invitation",
        lambda *args, **kwargs: None,
    )
    monkeypatch.setattr(
        service, "register_initial_admin_device",
        lambda *args, **kwargs: calls.append("device"),
    )
    result = service.begin_initial_admin_enrollment(
        object(),
        invitation_token="invalid",
        password="correct horse battery staple",
        device_label="Primary phone",
        device_public_key_pem=b"public-pem",
        mfa_encryption_key=b"k" * 32,
    )
    assert result is None
    assert calls == []


def test_device_failure_requires_transaction_rollback(monkeypatch):
    class Admin:
        id = uuid4()
        email = "admin@example.com"

    monkeypatch.setattr(service, "hash_password", lambda password: "argon2-hash")
    monkeypatch.setattr(service, "redeem_admin_invitation", lambda *args, **kwargs: Admin())
    monkeypatch.setattr(service, "register_initial_admin_device", lambda *args, **kwargs: None)

    with pytest.raises(RuntimeError, match="roll back"):
        service.begin_initial_admin_enrollment(
            object(),
            invitation_token="sd_inv_once",
            password="correct horse battery staple",
            device_label="Primary phone",
            device_public_key_pem=b"public-pem",
            mfa_encryption_key=b"k" * 32,
        )
