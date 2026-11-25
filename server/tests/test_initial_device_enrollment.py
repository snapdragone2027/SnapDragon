from uuid import uuid4

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec, ed25519

from app.security.initial_device_enrollment import register_initial_admin_device


class FakeConnection:
    def __init__(self, row=(uuid4(),)):
        self.row = row
        self.calls = []

    def execute(self, query, params):
        self.calls.append((query, params))
        return self

    def fetchone(self):
        return self.row


def _public_pem(key):
    return key.public_key().public_bytes(
        serialization.Encoding.PEM,
        serialization.PublicFormat.SubjectPublicKeyInfo,
    )


@pytest.mark.parametrize(
    ("key", "algorithm"),
    [(ed25519.Ed25519PrivateKey.generate(), "Ed25519"),
     (ec.generate_private_key(ec.SECP256R1()), "P-256")],
)
def test_registers_only_supported_public_key_for_pending_admin(key, algorithm):
    connection = FakeConnection()
    admin_id = uuid4()
    result = register_initial_admin_device(
        connection,
        admin_user_id=admin_id,
        device_label="  Primary phone  ",
        public_key_pem=_public_pem(key),
    )
    assert result == connection.row[0]
    sql, params = connection.calls[1]
    assert "u.status = 'pending'" in sql
    assert "NOT EXISTS" in sql
    assert params[1] == "Primary phone"
    assert params[2] == _public_pem(key).strip()
    assert params[3] == algorithm
    assert params[4] == admin_id


def test_existing_device_or_non_pending_admin_cannot_register_initial_device():
    connection = FakeConnection(row=None)
    assert register_initial_admin_device(
        connection,
        admin_user_id=uuid4(),
        device_label="Phone",
        public_key_pem=_public_pem(ed25519.Ed25519PrivateKey.generate()),
    ) is None


def test_rejects_private_key_pem_and_unsupported_key_type():
    private_pem = ed25519.Ed25519PrivateKey.generate().private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    )
    connection = FakeConnection()
    with pytest.raises(ValueError):
        register_initial_admin_device(
            connection, admin_user_id=uuid4(), device_label="Phone",
            public_key_pem=private_pem,
        )
    with pytest.raises(ValueError):
        register_initial_admin_device(
            connection, admin_user_id=uuid4(), device_label="Phone",
            public_key_pem=_public_pem(ec.generate_private_key(ec.SECP384R1())),
        )
    assert connection.calls == []


@pytest.mark.parametrize("label", ["", " " , "x" * 121])
def test_rejects_invalid_device_label(label):
    with pytest.raises(ValueError):
        register_initial_admin_device(
            FakeConnection(), admin_user_id=uuid4(), device_label=label,
            public_key_pem=_public_pem(ed25519.Ed25519PrivateKey.generate()),
        )
