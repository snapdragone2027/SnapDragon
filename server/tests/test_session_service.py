from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

from app.security import session_service


def test_login_creates_session_and_both_credentials_in_one_transaction(monkeypatch):
    connection = MagicMock()
    admin_id = uuid4()
    session_id = uuid4()
    access_expiry = datetime.now(timezone.utc)

    monkeypatch.setattr(session_service, "authenticate_admin_device", lambda *a, **k: admin_id)
    monkeypatch.setattr(session_service, "_new_refresh_token", lambda: ("sd_rt_test-token-value-long-enough-000000000000000000000000", b"h" * 32))
    create = MagicMock(return_value=session_id)
    monkeypatch.setattr(session_service, "create_session", create)
    monkeypatch.setattr(
        session_service,
        "issue_access_token",
        lambda *a, **k: SimpleNamespace(token="sd_at_access-token-value-long-enough", expires_at=access_expiry),
    )
    audit = MagicMock()
    monkeypatch.setattr(session_service, "record_admin_audit_event", audit)

    result = session_service.login_and_issue_credentials(
        connection,
        email="admin@example.test",
        password="a-long-password",
        totp_code="123456",
        device_id=uuid4(),
        challenge_id=uuid4(),
        challenge_nonce=b"n" * 32,
        device_signature=b"signature",
        source_ip="192.0.2.2",
        redis=MagicMock(),
        rate_limit_secret=b"r" * 32,
        mfa_encryption_key=b"m" * 32,
    )

    assert result.session_id == session_id
    assert result.access_token.startswith("sd_at_")
    assert result.refresh_token.startswith("sd_rt_")
    create.assert_called_once()
    audit.assert_called_once()


def test_refresh_requires_device_challenge_before_rotation(monkeypatch):
    connection = MagicMock()
    old_session_id, admin_id, device_id = uuid4(), uuid4(), uuid4()
    connection.execute.return_value.fetchone.return_value = (
        old_session_id,
        admin_id,
        device_id,
    )
    proof = MagicMock(return_value=False)
    monkeypatch.setattr(session_service, "verify_and_consume_device_challenge", proof)
    rotate = MagicMock()
    monkeypatch.setattr(session_service, "rotate_refresh_session", rotate)

    result = session_service.refresh_admin_credentials(
        connection,
        refresh_token="sd_rt_" + "x" * 64,
        challenge_id=uuid4(),
        challenge_nonce=b"n" * 32,
        device_signature=b"signature",
        source_ip="192.0.2.2",
    )

    assert result is None
    proof.assert_called_once()
    rotate.assert_not_called()


def test_refresh_rotates_and_issues_access_token(monkeypatch):
    connection = MagicMock()
    old_session_id, new_session_id, admin_id, device_id = uuid4(), uuid4(), uuid4(), uuid4()
    connection.execute.return_value.fetchone.return_value = (
        old_session_id,
        admin_id,
        device_id,
    )
    monkeypatch.setattr(session_service, "verify_and_consume_device_challenge", lambda *a, **k: True)
    monkeypatch.setattr(session_service, "_new_refresh_token", lambda: ("sd_rt_" + "y" * 64, b"z" * 32))
    monkeypatch.setattr(session_service, "rotate_refresh_session", lambda *a, **k: new_session_id)
    expires = datetime.now(timezone.utc)
    monkeypatch.setattr(
        session_service,
        "issue_access_token",
        lambda *a, **k: SimpleNamespace(token="sd_at_" + "a" * 64, expires_at=expires),
    )
    audit = MagicMock()
    monkeypatch.setattr(session_service, "record_admin_audit_event", audit)

    result = session_service.refresh_admin_credentials(
        connection,
        refresh_token="sd_rt_" + "x" * 64,
        challenge_id=uuid4(),
        challenge_nonce=b"n" * 32,
        device_signature=b"signature",
        source_ip="192.0.2.2",
    )

    assert result.session_id == new_session_id
    assert result.refresh_token == "sd_rt_" + "y" * 64
    audit.assert_called_once()


def test_logout_only_revokes_sessions_owned_by_admin(monkeypatch):
    connection = MagicMock()
    connection.execute.return_value.fetchone.return_value = None
    revoke = MagicMock()
    monkeypatch.setattr(session_service, "revoke_session", revoke)

    result = session_service.logout_admin_session(
        connection,
        session_id=uuid4(),
        admin_user_id=uuid4(),
        source_ip="192.0.2.2",
    )

    assert result is False
    revoke.assert_not_called()
