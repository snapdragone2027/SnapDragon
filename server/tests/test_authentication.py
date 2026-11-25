from uuid import uuid4

import pytest

from app.security.access_tokens import AccessPrincipal
from app.security.authentication import (
    AuthenticationError,
    extract_bearer_token,
    require_admin_principal,
)


@pytest.mark.parametrize(
    ("header", "expected"),
    [
        ("Bearer sd_at_abc123", "sd_at_abc123"),
        ("bearer sd_at_abc123", "sd_at_abc123"),
    ],
)
def test_extract_bearer_token_accepts_bearer_scheme_case_insensitively(header, expected):
    assert extract_bearer_token(header) == expected


@pytest.mark.parametrize(
    "header",
    [
        None,
        "",
        "sd_at_abc123",
        "Basic sd_at_abc123",
        "Bearer",
        "Bearer ",
        "Bearer  sd_at_abc123",
        "Bearer sd_at_abc123 ",
        "Bearer sd_at_abc123 other",
        "Bearer sd_at_abc123\t",
    ],
)
def test_extract_bearer_token_rejects_missing_or_ambiguous_credentials(header):
    with pytest.raises(AuthenticationError):
        extract_bearer_token(header)


class _Result:
    def __init__(self, row):
        self.row = row

    def fetchone(self):
        return self.row


class _Connection:
    def __init__(self, row):
        self.row = row
        self.calls = []

    def execute(self, query, params):
        self.calls.append((query, params))
        return _Result(self.row)


def test_require_admin_principal_returns_database_verified_principal():
    expected = AccessPrincipal(uuid4(), uuid4(), uuid4())
    connection = _Connection(
        (expected.admin_user_id, expected.session_id, expected.device_id)
    )

    actual = require_admin_principal(
        connection, authorization="Bearer sd_at_" + "c" * 43
    )

    assert actual == expected
    assert len(connection.calls) == 1


def test_require_admin_principal_rejects_invalid_token():
    connection = _Connection(None)

    with pytest.raises(AuthenticationError, match="invalid or expired"):
        require_admin_principal(
            connection, authorization="Bearer sd_at_" + "d" * 43
        )


def test_require_admin_principal_rejects_header_before_database_lookup():
    connection = _Connection(None)

    with pytest.raises(AuthenticationError, match="missing"):
        require_admin_principal(connection, authorization=None)

    assert connection.calls == []
