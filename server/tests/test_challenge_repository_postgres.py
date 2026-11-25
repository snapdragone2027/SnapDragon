"""PostgreSQL integration tests for single-use administrator device challenges."""

import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier
from uuid import uuid4

import psycopg
import pytest

from app.security.admin_repository import create_admin_user
from app.security.challenge_repository import consume_challenge, issue_challenge
from app.security.passwords import hash_password

DATABASE_URL = os.getenv("SNAPDRAGON_TEST_DATABASE_URL")


@pytest.fixture
def migrated_database():
    if not DATABASE_URL:
        pytest.skip("PostgreSQL test database is not configured")
    migration = Path(__file__).parents[1] / "migrations" / "0001_admin_foundation.sql"
    with psycopg.connect(DATABASE_URL, autocommit=True) as connection:
        exists = connection.execute(
            "SELECT to_regclass('public.admin_users') IS NOT NULL"
        ).fetchone()[0]
        if not exists:
            connection.execute(migration.read_text(encoding="utf-8"), prepare=False)
    return DATABASE_URL


def _active_admin_and_device(connection):
    admin = create_admin_user(
        connection,
        email=f"challenge-{uuid4()}@example.com",
        password_hash=hash_password("correct horse battery staple 2026"),
    )
    connection.execute(
        "UPDATE admin_users SET status = 'active' WHERE id = %s",
        (admin.id,),
    )
    device_id = uuid4()
    connection.execute(
        """
        INSERT INTO admin_devices
            (id, admin_user_id, device_label, public_key, key_algorithm)
        VALUES (%s, %s, 'test device', %s, 'Ed25519')
        """,
        (device_id, admin.id, b"p" * 32),
    )
    return admin.id, device_id


def test_challenge_nonce_is_single_use_and_bound_to_identity_and_purpose(migrated_database):
    with psycopg.connect(migrated_database) as connection:
        admin_id, device_id = _active_admin_and_device(connection)
        challenge = issue_challenge(
            connection,
            admin_user_id=admin_id,
            device_id=device_id,
            purpose="login",
        )
        connection.commit()

        assert len(challenge.nonce) == 32
        assert challenge.expires_at is not None
        assert consume_challenge(
            connection,
            challenge_id=challenge.id,
            admin_user_id=admin_id,
            device_id=device_id,
            nonce=challenge.nonce,
            purpose="refresh",
        ) is False
        assert consume_challenge(
            connection,
            challenge_id=challenge.id,
            admin_user_id=uuid4(),
            device_id=device_id,
            nonce=challenge.nonce,
            purpose="login",
        ) is False
        assert consume_challenge(
            connection,
            challenge_id=challenge.id,
            admin_user_id=admin_id,
            device_id=device_id,
            nonce=b"x" * 32,
            purpose="login",
        ) is False
        assert consume_challenge(
            connection,
            challenge_id=challenge.id,
            admin_user_id=admin_id,
            device_id=device_id,
            nonce=challenge.nonce,
            purpose="login",
        ) is True
        connection.commit()
        assert consume_challenge(
            connection,
            challenge_id=challenge.id,
            admin_user_id=admin_id,
            device_id=device_id,
            nonce=challenge.nonce,
            purpose="login",
        ) is False


def test_challenge_expiry_and_revoked_device_are_rejected(migrated_database):
    with psycopg.connect(migrated_database) as connection:
        admin_id, device_id = _active_admin_and_device(connection)
        expired = issue_challenge(
            connection,
            admin_user_id=admin_id,
            device_id=device_id,
            purpose="login",
        )
        connection.execute(
            "UPDATE admin_challenges SET created_at = now() - interval '2 minutes', expires_at = now() - interval '1 second' WHERE id = %s",
            (expired.id,),
        )
        connection.execute(
            "UPDATE admin_devices SET revoked_at = now() WHERE id = %s",
            (device_id,),
        )
        connection.commit()

        assert consume_challenge(
            connection,
            challenge_id=expired.id,
            admin_user_id=admin_id,
            device_id=device_id,
            nonce=expired.nonce,
            purpose="login",
        ) is False
        with pytest.raises(ValueError, match="not active"):
            issue_challenge(
                connection,
                admin_user_id=admin_id,
                device_id=device_id,
                purpose="login",
            )


def test_challenge_cannot_be_issued_to_pending_admin(migrated_database):
    with psycopg.connect(migrated_database) as connection:
        admin = create_admin_user(
            connection,
            email=f"pending-{uuid4()}@example.com",
            password_hash=hash_password("correct horse battery staple 2026"),
        )
        device_id = uuid4()
        connection.execute(
            """
            INSERT INTO admin_devices
                (id, admin_user_id, device_label, public_key, key_algorithm)
            VALUES (%s, %s, 'pending device', %s, 'Ed25519')
            """,
            (device_id, admin.id, b"q" * 32),
        )
        with pytest.raises(ValueError, match="not active"):
            issue_challenge(
                connection,
                admin_user_id=admin.id,
                device_id=device_id,
                purpose="login",
            )


def test_concurrent_challenge_replay_is_accepted_exactly_once(migrated_database):
    with psycopg.connect(migrated_database) as connection:
        admin_id, device_id = _active_admin_and_device(connection)
        challenge = issue_challenge(
            connection,
            admin_user_id=admin_id,
            device_id=device_id,
            purpose="sensitive_action",
        )
        connection.commit()

    barrier = Barrier(2)

    def attempt():
        with psycopg.connect(migrated_database) as connection:
            barrier.wait(timeout=10)
            accepted = consume_challenge(
                connection,
                challenge_id=challenge.id,
                admin_user_id=admin_id,
                device_id=device_id,
                nonce=challenge.nonce,
                purpose="sensitive_action",
            )
            connection.commit()
            return accepted

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(lambda _: attempt(), range(2)))
    assert sorted(results) == [False, True]


@pytest.mark.parametrize(
    "kwargs, error",
    [
        ({"purpose": "unknown"}, ValueError),
        ({"ttl_seconds": 29}, ValueError),
        ({"ttl_seconds": True}, TypeError),
    ],
)
def test_challenge_issue_rejects_invalid_parameters(migrated_database, kwargs, error):
    with psycopg.connect(migrated_database) as connection:
        admin_id, device_id = _active_admin_and_device(connection)
        with pytest.raises(error):
            issue_challenge(
                connection,
                admin_user_id=admin_id,
                device_id=device_id,
                purpose=kwargs.pop("purpose", "login"),
                **kwargs,
            )


def test_challenge_consume_rejects_invalid_nonce(migrated_database):
    with psycopg.connect(migrated_database) as connection:
        with pytest.raises(ValueError, match="32 bytes"):
            consume_challenge(
                connection,
                challenge_id=uuid4(),
                admin_user_id=uuid4(),
                device_id=uuid4(),
                nonce=b"short",
                purpose="login",
            )
