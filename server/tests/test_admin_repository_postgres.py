"""PostgreSQL integration tests for the administrator repository."""

import os
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

import psycopg
import pytest
from psycopg.errors import UniqueViolation

from app.security.admin_repository import (
    activate_pending_admin_account,
    activate_pending_totp_enrollment,
    consume_recovery_code,
    consume_totp_step,
    create_admin_user,
    get_admin_by_email,
    save_pending_totp_enrollment,
    store_recovery_code_hash,
)
from app.security.passwords import hash_password
from app.security.initial_device_enrollment import register_initial_admin_device
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ed25519


DATABASE_URL = os.getenv("SNAPDRAGON_TEST_DATABASE_URL")


@pytest.fixture
def migrated_database():
    """Apply each schema migration once, even when tests run in any order."""
    if not DATABASE_URL:
        pytest.skip("PostgreSQL test database is not configured")

    migrations = Path(__file__).parents[1] / "migrations"
    with psycopg.connect(DATABASE_URL, autocommit=True) as connection:
        exists = connection.execute(
            "SELECT to_regclass('public.admin_users') IS NOT NULL"
        ).fetchone()[0]
        if not exists:
            connection.execute(
                (migrations / "0001_admin_foundation.sql").read_text(encoding="utf-8"),
                prepare=False,
            )
        has_pending_column = connection.execute(
            """
            SELECT EXISTS (
                SELECT 1 FROM information_schema.columns
                WHERE table_schema = 'public' AND table_name = 'admin_mfa'
                  AND column_name = 'pending_totp_secret_ciphertext'
            )
            """
        ).fetchone()[0]
        if not has_pending_column:
            connection.execute(
                (migrations / "0002_totp_enrollment_staging.sql").read_text(encoding="utf-8"),
                prepare=False,
            )
    return DATABASE_URL


def test_admin_repository_creates_pending_user_and_normalizes_email(migrated_database):
    email = f"Admin-{uuid4()}@Example.com"
    encoded = hash_password("correct horse battery staple 2026")

    with psycopg.connect(migrated_database) as connection:
        created = create_admin_user(
            connection,
            email=f"  {email} ",
            password_hash=encoded,
        )
        assert created.email == email.lower()
        assert created.password_hash == encoded
        assert created.role == "platform_admin"
        assert created.status == "pending"

        fetched = get_admin_by_email(connection, email=email.lower())
        assert fetched == created
        assert get_admin_by_email(connection, email=f"missing-{uuid4()}@example.com") is None

        with pytest.raises(UniqueViolation):
            create_admin_user(connection, email=email.lower(), password_hash=encoded)
        connection.rollback()


def test_admin_repository_rejects_non_argon2id_hash():
    from app.security.admin_repository import _validate_password_hash

    with pytest.raises(ValueError, match="Argon2id"):
        _validate_password_hash("plaintext-is-never-accepted")


def _create_totp_enabled_admin(database_url):
    email = f"totp-{uuid4()}@example.com"
    encoded = hash_password("correct horse battery staple 2026")
    with psycopg.connect(database_url) as connection:
        admin = create_admin_user(connection, email=email, password_hash=encoded)
        connection.execute("UPDATE admin_users SET status = 'active' WHERE id = %s", (admin.id,))
        connection.execute(
            """
            INSERT INTO admin_mfa (admin_user_id, totp_secret_ciphertext, totp_enabled_at)
            VALUES (%s, %s, now())
            """,
            (admin.id, b"test-only-encrypted-secret-placeholder"),
        )
    return admin.id


def _create_active_admin(database_url):
    email = f"enroll-{uuid4()}@example.com"
    with psycopg.connect(database_url) as connection:
        admin = create_admin_user(
            connection,
            email=email,
            password_hash=hash_password("correct horse battery staple 2026"),
        )
        connection.execute("UPDATE admin_users SET status = 'active' WHERE id = %s", (admin.id,))
    return admin.id


def test_totp_enrollment_is_pending_then_activated_once(migrated_database):
    admin_id = _create_active_admin(migrated_database)
    encrypted = b"e" * 29

    with psycopg.connect(migrated_database) as connection:
        assert save_pending_totp_enrollment(
            connection, admin_user_id=admin_id, encrypted_secret=encrypted
        ) is True
        connection.commit()

    with psycopg.connect(migrated_database) as connection:
        row = connection.execute(
            """
            SELECT totp_secret_ciphertext, totp_enabled_at,
                   pending_totp_secret_ciphertext, pending_totp_expires_at
            FROM admin_mfa WHERE admin_user_id = %s
            """,
            (admin_id,),
        ).fetchone()
        assert row == (None, None, encrypted, row[3])
        assert row[3] is not None

        assert activate_pending_totp_enrollment(
            connection, admin_user_id=admin_id, matched_step=500
        ) is True
        connection.commit()

    with psycopg.connect(migrated_database) as connection:
        row = connection.execute(
            """
            SELECT totp_secret_ciphertext, totp_enabled_at,
                   pending_totp_secret_ciphertext, pending_totp_expires_at,
                   last_accepted_totp_step
            FROM admin_mfa WHERE admin_user_id = %s
            """,
            (admin_id,),
        ).fetchone()
        assert row[0] == encrypted
        assert row[1] is not None
        assert row[2:4] == (None, None)
        assert row[4] == 500
        assert activate_pending_totp_enrollment(
            connection, admin_user_id=admin_id, matched_step=501
        ) is False


def test_totp_enrollment_rejects_expired_pending_secret(migrated_database):
    admin_id = _create_active_admin(migrated_database)
    with psycopg.connect(migrated_database) as connection:
        assert save_pending_totp_enrollment(
            connection, admin_user_id=admin_id, encrypted_secret=b"z" * 29
        )
        connection.execute(
            "UPDATE admin_mfa SET pending_totp_expires_at = now() - interval '1 second' WHERE admin_user_id = %s",
            (admin_id,),
        )
        assert activate_pending_totp_enrollment(
            connection, admin_user_id=admin_id, matched_step=600
        ) is False
        connection.commit()


def test_totp_enrollment_rejects_inactive_admin_and_invalid_ciphertext(migrated_database):
    admin_id = uuid4()
    with psycopg.connect(migrated_database) as connection:
        assert save_pending_totp_enrollment(
            connection, admin_user_id=admin_id, encrypted_secret=b"q" * 29
        ) is False
        with pytest.raises(ValueError, match="malformed"):
            save_pending_totp_enrollment(
                connection, admin_user_id=admin_id, encrypted_secret=b"short"
            )


def test_totp_step_can_only_be_consumed_once_and_must_increase(migrated_database):
    admin_id = _create_totp_enabled_admin(migrated_database)
    with psycopg.connect(migrated_database) as connection:
        assert consume_totp_step(connection, admin_user_id=admin_id, matched_step=100) is True
        connection.commit()
        assert consume_totp_step(connection, admin_user_id=admin_id, matched_step=100) is False
        assert consume_totp_step(connection, admin_user_id=admin_id, matched_step=99) is False
        assert consume_totp_step(connection, admin_user_id=admin_id, matched_step=101) is True
        connection.commit()


def test_totp_step_rejects_missing_or_disabled_mfa(migrated_database):
    admin_id = _create_totp_enabled_admin(migrated_database)
    with psycopg.connect(migrated_database) as connection:
        assert consume_totp_step(connection, admin_user_id=uuid4(), matched_step=200) is False
        connection.execute(
            """
            UPDATE admin_mfa SET totp_enabled_at = NULL, totp_secret_ciphertext = NULL
            WHERE admin_user_id = %s
            """,
            (admin_id,),
        )
        assert consume_totp_step(connection, admin_user_id=admin_id, matched_step=200) is False
        connection.commit()


def test_concurrent_totp_replay_is_accepted_exactly_once(migrated_database):
    admin_id = _create_totp_enabled_admin(migrated_database)
    barrier = Barrier(2)

    def attempt():
        with psycopg.connect(migrated_database) as connection:
            barrier.wait(timeout=10)
            accepted = consume_totp_step(connection, admin_user_id=admin_id, matched_step=300)
            connection.commit()
            return accepted

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(lambda _: attempt(), range(2)))
    assert sorted(results) == [False, True]


def test_totp_step_rejects_invalid_values(migrated_database):
    with psycopg.connect(migrated_database) as connection:
        with pytest.raises(TypeError, match="integer"):
            consume_totp_step(connection, admin_user_id=uuid4(), matched_step=True)
        with pytest.raises(ValueError, match="non-negative"):
            consume_totp_step(connection, admin_user_id=uuid4(), matched_step=-1)


def test_recovery_code_hash_is_single_use(migrated_database):
    admin_id = _create_totp_enabled_admin(migrated_database)
    digest = b"r" * 32
    with psycopg.connect(migrated_database) as connection:
        store_recovery_code_hash(connection, admin_user_id=admin_id, code_hash=digest)
        connection.commit()
        assert consume_recovery_code(connection, admin_user_id=admin_id, code_hash=digest) is True
        connection.commit()
        assert consume_recovery_code(connection, admin_user_id=admin_id, code_hash=digest) is False
        assert consume_recovery_code(connection, admin_user_id=uuid4(), code_hash=digest) is False
        connection.commit()


def test_concurrent_recovery_code_replay_is_accepted_exactly_once(migrated_database):
    admin_id = _create_totp_enabled_admin(migrated_database)
    digest = b"c" * 32
    with psycopg.connect(migrated_database) as connection:
        store_recovery_code_hash(connection, admin_user_id=admin_id, code_hash=digest)

    barrier = Barrier(2)

    def attempt():
        with psycopg.connect(migrated_database) as connection:
            barrier.wait(timeout=10)
            accepted = consume_recovery_code(connection, admin_user_id=admin_id, code_hash=digest)
            connection.commit()
            return accepted

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(lambda _: attempt(), range(2)))
    assert sorted(results) == [False, True]


def test_recovery_code_hash_validation(migrated_database):
    with psycopg.connect(migrated_database) as connection:
        with pytest.raises(ValueError, match="32 bytes"):
            store_recovery_code_hash(connection, admin_user_id=uuid4(), code_hash=b"short")
        with pytest.raises(ValueError, match="32 bytes"):
            consume_recovery_code(connection, admin_user_id=uuid4(), code_hash=b"short")



def test_pending_admin_activates_only_after_totp_and_initial_device(migrated_database):
    email = f"first-device-{uuid4()}@example.com"
    with psycopg.connect(migrated_database) as connection:
        admin = create_admin_user(
            connection,
            email=email,
            password_hash=hash_password("correct horse battery staple 2026"),
        )
        private_key = ed25519.Ed25519PrivateKey.generate()
        public_pem = private_key.public_key().public_bytes(
            serialization.Encoding.PEM,
            serialization.PublicFormat.SubjectPublicKeyInfo,
        )
        device_id = register_initial_admin_device(
            connection,
            admin_user_id=admin.id,
            device_label="Primary phone",
            public_key_pem=public_pem,
        )
        assert device_id is not None
        assert register_initial_admin_device(
            connection,
            admin_user_id=admin.id,
            device_label="Second phone",
            public_key_pem=public_pem,
        ) is None

        assert save_pending_totp_enrollment(
            connection, admin_user_id=admin.id, encrypted_secret=b"e" * 29
        ) is True
        assert activate_pending_admin_account(
            connection, admin_user_id=admin.id
        ) is False
        assert activate_pending_totp_enrollment(
            connection, admin_user_id=admin.id, matched_step=700
        ) is True
        assert activate_pending_admin_account(
            connection, admin_user_id=admin.id
        ) is True
        connection.commit()

    with psycopg.connect(migrated_database) as connection:
        status = connection.execute(
            "SELECT status FROM admin_users WHERE id = %s", (admin.id,)
        ).fetchone()[0]
        assert status == "active"


def test_pending_admin_cannot_activate_without_device(migrated_database):
    email = f"no-device-{uuid4()}@example.com"
    with psycopg.connect(migrated_database) as connection:
        admin = create_admin_user(
            connection,
            email=email,
            password_hash=hash_password("correct horse battery staple 2026"),
        )
        assert save_pending_totp_enrollment(
            connection, admin_user_id=admin.id, encrypted_secret=b"e" * 29
        ) is True
        assert activate_pending_totp_enrollment(
            connection, admin_user_id=admin.id, matched_step=701
        ) is True
        assert activate_pending_admin_account(
            connection, admin_user_id=admin.id
        ) is False
        connection.rollback()
