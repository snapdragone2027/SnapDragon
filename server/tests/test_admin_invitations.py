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
