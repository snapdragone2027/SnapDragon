from datetime import datetime, timezone
from uuid import uuid4

import pyotp
import pytest

from app.security.initial_admin_activation import complete_initial_admin_enrollment
from app.security.mfa_encryption import encrypt_totp_secret


class FakeConnection:
    def __init__(self, row):
        self.row = row
        self.calls = []

    def execute(self, query, params):
        self.calls.append(query)
        if "SELECT pending_totp_secret_ciphertext" in query:
            return self
        if "UPDATE admin_mfa" in query:
            return self
        if "UPDATE admin_users" in query:
            return self
        return self

    def fetchone(self):
        if "SELECT pending_totp_secret_ciphertext" in self.calls[-1]:
            return self.row
        return (uuid4(),)


def test_initial_activation_rejects_invalid_code_without_database_mutation():
    admin_id = uuid4()
    now = datetime.fromtimestamp(1_700_000_000, tz=timezone.utc)
    secret = "JBSWY3DPEHPK3PXPJBSWY3DPEHPK3PXP"
    encrypted = encrypt_totp_secret(
        secret=secret, key=b"k" * 32, admin_user_id=admin_id
    )
    connection = FakeConnection((encrypted,))
    assert complete_initial_admin_enrollment(
        connection, admin_user_id=admin_id, code="000000",
        encryption_key=b"k" * 32, now=now,
    ) is False
    assert len(connection.calls) == 1


def test_initial_activation_promotes_totp_then_activates_account():
    admin_id = uuid4()
    now = datetime.fromtimestamp(1_700_000_000, tz=timezone.utc)
    secret = "JBSWY3DPEHPK3PXPJBSWY3DPEHPK3PXP"
    code = pyotp.TOTP(secret).at(now)
    encrypted = encrypt_totp_secret(
        secret=secret, key=b"k" * 32, admin_user_id=admin_id
    )
    connection = FakeConnection((encrypted,))
    assert complete_initial_admin_enrollment(
        connection, admin_user_id=admin_id, code=code,
        encryption_key=b"k" * 32, now=now,
    ) is True
    assert len(connection.calls) == 3


def test_initial_activation_fails_closed_without_pending_enrollment():
    connection = FakeConnection(None)
    assert complete_initial_admin_enrollment(
        connection, admin_user_id=uuid4(), code="123456",
        encryption_key=b"k" * 32,
    ) is False
    assert len(connection.calls) == 1
