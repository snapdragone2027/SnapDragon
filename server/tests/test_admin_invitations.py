from datetime import datetime, timezone
from uuid import UUID, uuid4

import pytest

from app.security.admin_invitations import (
    consume_enrollment_invitation,
    create_enrollment_invitation,
)


class FakeCursor:
    def __init__(self, row=None):
        self.row = row

    def fetchone(self):
        return self.row


class FakeConnection:
    def __init__(self, row=None):
        self.row = row
        self.calls = []

    def execute(self, query, params):
        self.calls.append((query, params))
        return FakeCursor(self.row)


def test_create_invitation_stores_digest_and_returns_raw_token_once():
    connection = FakeConnection()
    invitation, token = create_enrollment_invitation(
        connection,
        email="  Admin@Example.com ",
        ttl_seconds=600,
    )

    assert invitation.email == "admin@example.com"
    assert token.startswith("sd_inv_")
    assert len(connection.calls) == 1
    query, params = connection.calls[0]
    assert "INSERT INTO admin_enrollment_invitations" in query
    assert params[1] == "admin@example.com"
    assert params[2] != token
    assert isinstance(params[2], bytes) and len(params[2]) == 32
    assert params[3] is None
    assert params[4] == invitation.expires_at


@pytest.mark.parametrize("ttl", [True, 0, 299, 86401, "600"])
def test_create_invitation_rejects_invalid_ttl(ttl):
    connection = FakeConnection()
    with pytest.raises((TypeError, ValueError)):
        create_enrollment_invitation(connection, email="a@example.com", ttl_seconds=ttl)
    assert connection.calls == []


@pytest.mark.parametrize("email", ["", "missing-at", "two@@example.com", "a @example.com"])
def test_create_invitation_rejects_invalid_email(email):
    connection = FakeConnection()
    with pytest.raises(ValueError):
        create_enrollment_invitation(connection, email=email)
    assert connection.calls == []


def test_consume_invitation_uses_digest_and_atomic_expiry_single_use_update():
    invitation_id = uuid4()
    expires_at = datetime.now(timezone.utc)
    connection = FakeConnection((invitation_id, "admin@example.com", expires_at))
    _, token = create_enrollment_invitation(
        FakeConnection(), email="admin@example.com"
    )

    consumed = consume_enrollment_invitation(connection, token=token)

    assert consumed is not None
    assert consumed.id == invitation_id
    assert consumed.email == "admin@example.com"
    query, params = connection.calls[0]
    assert "UPDATE admin_enrollment_invitations" in query
    assert "consumed_at IS NULL" in query
    assert "expires_at > now()" in query
    assert len(params[0]) == 32
    assert params[0] != token


def test_invalid_or_replayed_invitation_returns_none_without_mutation():
    connection = FakeConnection()
    assert consume_enrollment_invitation(connection, token="wrong") is None
    assert connection.calls == []

    valid_token = create_enrollment_invitation(
        FakeConnection(), email="admin@example.com"
    )[1]
    connection.row = None
    assert consume_enrollment_invitation(connection, token=valid_token) is None
    assert len(connection.calls) == 1


def test_redeem_invitation_binds_email_and_creates_pending_admin_atomically(monkeypatch):
    from app.security.admin_invitations import redeem_enrollment_invitation
    from app.security.admin_repository import AdminUser

    token = create_enrollment_invitation(
        FakeConnection(), email="admin@example.com"
    )[1]
    invitation_id = uuid4()
    connection = FakeConnection((invitation_id,))
    expected = AdminUser(
        uuid4(),
        "admin@example.com",
        "$argon2id$" + "x" * 30,
        "platform_admin",
        "pending",
    )
    created = []
    audited = []

    def fake_create_admin(conn, *, email, password_hash):
        created.append((conn, email, password_hash))
        return expected

    def fake_audit(conn, **kwargs):
        audited.append((conn, kwargs))

    monkeypatch.setattr(
        "app.security.admin_repository.create_admin_user", fake_create_admin
    )
    monkeypatch.setattr(
        "app.security.audit_repository.record_admin_audit_event", fake_audit
    )

    result = redeem_enrollment_invitation(
        connection,
        email=" Admin@Example.com ",
        token=token,
        password_hash=expected.password_hash,
    )

    assert result == expected
    assert created == [(connection, "admin@example.com", expected.password_hash)]
    assert len(audited) == 1
    assert audited[0][1]["action"] == "admin.invitation.redeemed"
    assert token not in repr(connection.calls)
    query, params = connection.calls[0]
    assert "email_normalized = %s" in query
    assert "consumed_at IS NULL" in query
    assert "expires_at > now()" in query
    assert params[0] != token
    assert params[1] == "admin@example.com"


def test_redeem_invitation_rejects_email_mismatch_or_invalid_token(monkeypatch):
    from app.security.admin_invitations import redeem_enrollment_invitation

    called = []
    monkeypatch.setattr(
        "app.security.admin_repository.create_admin_user",
        lambda *args, **kwargs: called.append(True),
    )
    monkeypatch.setattr(
        "app.security.audit_repository.record_admin_audit_event",
        lambda *args, **kwargs: None,
    )

    connection = FakeConnection()
    assert redeem_enrollment_invitation(
        connection,
        email="admin@example.com",
        token="not-a-valid-invitation",
        password_hash="$argon2id$" + "x" * 30,
    ) is None
    assert connection.calls == []
    assert called == []

    token = create_enrollment_invitation(
        FakeConnection(), email="admin@example.com"
    )[1]
    assert redeem_enrollment_invitation(
        connection,
        email="different@example.com",
        token=token,
        password_hash="$argon2id$" + "x" * 30,
    ) is None
    assert len(connection.calls) == 1
    assert called == []
