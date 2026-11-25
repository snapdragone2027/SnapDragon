from datetime import datetime, timezone
from uuid import uuid4

import pytest

from app.security.access_tokens import (
    AccessPrincipal,
    authenticate_access_token,
    issue_access_token,
)


class _Result:
    def __init__(self, row):
        self._row = row

    def fetchone(self):
        return self._row


class _Connection:
    def __init__(self, row=None):
        self.row = row
        self.calls = []

    def execute(self, query, params):
        self.calls.append((query, params))
        return _Result(self.row)


def test_issue_access_token_persists_only_digest_for_live_session():
    expires = datetime.now(timezone.utc)
    session_id = uuid4()
    connection = _Connection((expires,))

    issued = issue_access_token(connection, session_id=session_id)

    assert issued.token.startswith("sd_at_")
    assert len(issued.token) >= 40
    assert issued.expires_at == expires
    query, params = connection.calls[0]
    assert "admin_access_tokens" in query
    assert params[1] != issued.token.encode("ascii")
    assert len(params[1]) == 32
    assert params[2:] == (300, session_id)


@pytest.mark.parametrize("ttl", [0, 59, 901, True, "300"])
def test_issue_access_token_rejects_invalid_ttl(ttl):
    with pytest.raises((TypeError, ValueError)):
        issue_access_token(_Connection(), session_id=uuid4(), ttl_seconds=ttl)


def test_issue_access_token_rejects_inactive_or_untrusted_session():
    with pytest.raises(ValueError, match="not active"):
        issue_access_token(_Connection(None), session_id=uuid4())


def test_authenticate_returns_principal_for_live_token():
    admin_id, session_id, device_id = uuid4(), uuid4(), uuid4()
    connection = _Connection((admin_id, session_id, device_id))

    principal = authenticate_access_token(
        connection, token="sd_at_" + "a" * 43
    )

    assert principal == AccessPrincipal(
        admin_user_id=admin_id,
        session_id=session_id,
        device_id=device_id,
    )
    query, params = connection.calls[0]
    assert "s.revoked_at IS NULL" in query
    assert "a.status = 'active'" in query
    assert "d.revoked_at IS NULL" in query
    assert len(params[0]) == 32


@pytest.mark.parametrize("token", ["", "bad", "sd_at_é" + "a" * 40, None])
def test_authenticate_rejects_malformed_token_without_database_lookup(token):
    connection = _Connection()

    assert authenticate_access_token(connection, token=token) is None
    assert connection.calls == []


def test_authenticate_denies_unknown_expired_or_revoked_token():
    connection = _Connection(None)

    assert authenticate_access_token(
        connection, token="sd_at_" + "b" * 43
    ) is None
    assert len(connection.calls) == 1
