from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from app.security import admin_login


def _login_dependencies(monkeypatch, *, password_ok=True, totp_step=12345, proof_ok=True, consume_ok=True):
    admin = SimpleNamespace(
        id=uuid4(),
        email="admin@example.test",
        password_hash="$argon2id$test-hash",
        role="platform_admin",
        status="active",
    )
    connection = MagicMock()
    connection.execute.return_value.fetchone.return_value = (b"encrypted-totp",)

    monkeypatch.setattr(admin_login, "build_rate_limit_key", lambda *a, **k: "snapdragon:ratelimit:test:key")
    monkeypatch.setattr(admin_login, "consume_rate_limit", lambda *a, **k: (True, 1, 900))
    monkeypatch.setattr(admin_login, "get_admin_by_email", MagicMock(return_value=admin))
    monkeypatch.setattr(admin_login, "verify_password", lambda *a, **k: password_ok)
    monkeypatch.setattr(admin_login, "decrypt_totp_secret", lambda **k: "BASE32SECRET")
    monkeypatch.setattr(admin_login, "verify_totp_code", lambda *a, **k: totp_step)
    monkeypatch.setattr(admin_login, "verify_and_consume_device_challenge", MagicMock(return_value=proof_ok))
    monkeypatch.setattr(admin_login, "consume_totp_step", MagicMock(return_value=consume_ok))
    audit = MagicMock()
    monkeypatch.setattr(admin_login, "record_admin_audit_event", audit)
    return admin, connection, audit


def _call(connection):
    return admin_login.authenticate_admin_device(
        connection,
        email="admin@example.test",
        password="a-long-password-value",
        totp_code="123456",
        device_id=uuid4(),
        challenge_id=uuid4(),
        challenge_nonce=b"n" * 32,
        device_signature=b"signature",
        source_ip="192.0.2.10",
        redis=MagicMock(),
        rate_limit_secret=b"r" * 32,
        mfa_encryption_key=b"m" * 32,
    )


def test_login_requires_password_and_allows_no_factor_shortcut(monkeypatch):
    admin, connection, audit = _login_dependencies(monkeypatch, password_ok=False)

    with pytest.raises(admin_login.AdminLoginDenied):
        _call(connection)

    admin_login.verify_and_consume_device_challenge.assert_not_called()
    audit.assert_not_called()


def test_login_rejects_invalid_device_proof(monkeypatch):
    admin, connection, audit = _login_dependencies(monkeypatch, proof_ok=False)

    with pytest.raises(admin_login.AdminLoginDenied):
        _call(connection)

    admin_login.consume_totp_step.assert_not_called()
    audit.assert_not_called()


def test_login_rejects_replayed_totp_step(monkeypatch):
    admin, connection, audit = _login_dependencies(monkeypatch, consume_ok=False)

    with pytest.raises(admin_login.AdminLoginDenied):
        _call(connection)

    audit.assert_not_called()


def test_login_succeeds_only_after_all_factors(monkeypatch):
    admin, connection, audit = _login_dependencies(monkeypatch)

    assert _call(connection) == admin.id
    admin_login.verify_and_consume_device_challenge.assert_called_once()
    admin_login.consume_totp_step.assert_called_once()
    audit.assert_called_once()


def test_login_fails_closed_when_rate_limiter_is_unavailable(monkeypatch):
    admin, connection, audit = _login_dependencies(monkeypatch)
    monkeypatch.setattr(
        admin_login,
        "consume_rate_limit",
        MagicMock(side_effect=ConnectionError("redis unavailable")),
    )

    with pytest.raises(admin_login.AdminLoginUnavailable):
        _call(connection)

    admin_login.get_admin_by_email.assert_not_called()
    audit.assert_not_called()
