from uuid import uuid4

import psycopg
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ed25519

from app.security.admin_repository import create_admin_user
from app.security.challenge_repository import issue_challenge
from app.security.device_challenge_service import verify_and_consume_device_challenge
from app.security.device_proof import build_device_proof_message
from app.security.passwords import hash_password

from test_challenge_repository_postgres import DATABASE_URL, _active_admin_and_device, migrated_database


def _pem(public_key):
    return public_key.public_bytes(
        serialization.Encoding.PEM,
        serialization.PublicFormat.SubjectPublicKeyInfo,
    )


def _admin_with_key(connection):
    admin_id, device_id = _active_admin_and_device(connection)
    private_key = ed25519.Ed25519PrivateKey.generate()
    connection.execute(
        "UPDATE admin_devices SET public_key = %s WHERE id = %s",
        (_pem(private_key.public_key()), device_id),
    )
    connection.commit()
    return admin_id, device_id, private_key


def test_invalid_signature_does_not_burn_challenge_then_valid_proof_consumes_it(migrated_database):
    with psycopg.connect(migrated_database) as connection:
        admin_id, device_id, private_key = _admin_with_key(connection)
        challenge = issue_challenge(
            connection,
            admin_user_id=admin_id,
            device_id=device_id,
            purpose="login",
        )
        connection.commit()

        assert not verify_and_consume_device_challenge(
            connection,
            challenge_id=challenge.id,
            admin_user_id=admin_id,
            device_id=device_id,
            nonce=challenge.nonce,
            purpose="login",
            signature=b"invalid signature",
        )

        message = build_device_proof_message(
            challenge_id=challenge.id,
            nonce=challenge.nonce,
            purpose="login",
        )
        signature = private_key.sign(message)
        assert verify_and_consume_device_challenge(
            connection,
            challenge_id=challenge.id,
            admin_user_id=admin_id,
            device_id=device_id,
            nonce=challenge.nonce,
            purpose="login",
            signature=signature,
        )
        connection.commit()

        assert not verify_and_consume_device_challenge(
            connection,
            challenge_id=challenge.id,
            admin_user_id=admin_id,
            device_id=device_id,
            nonce=challenge.nonce,
            purpose="login",
            signature=signature,
        )


def test_revoked_device_cannot_verify_challenge(migrated_database):
    with psycopg.connect(migrated_database) as connection:
        admin_id, device_id, private_key = _admin_with_key(connection)
        challenge = issue_challenge(
            connection,
            admin_user_id=admin_id,
            device_id=device_id,
            purpose="sensitive_action",
        )
        message = build_device_proof_message(
            challenge_id=challenge.id,
            nonce=challenge.nonce,
            purpose="sensitive_action",
        )
        signature = private_key.sign(message)
        connection.execute(
            "UPDATE admin_devices SET revoked_at = now() WHERE id = %s",
            (device_id,),
        )
        connection.commit()

        assert not verify_and_consume_device_challenge(
            connection,
            challenge_id=challenge.id,
            admin_user_id=admin_id,
            device_id=device_id,
            nonce=challenge.nonce,
            purpose="sensitive_action",
            signature=signature,
        )
