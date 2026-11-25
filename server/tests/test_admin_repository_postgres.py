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
    consume_recovery_code,
    consume_totp_step,
    create_admin_user,
    get_admin_by_email,
    store_recovery_code_hash,
)
from app.security.passwords import hash_password


DATABASE_URL = os.getenv("SNAPDRAGON_TEST_DATABASE_URL")


@pytest.fixture
def migrated_database():
    """Ensure this test module works independently of pytest file ordering."""
    if not DATABASE_URL:
        pytest.skip("PostgreSQL test database is not configured")

    migration = Path(__file__).parents[1] / "migrations" / "0001_admin_foundation.sql"
    sql = migration.read_text(encoding="utf-8")
    with psycopg.connect(DATABASE_URL, autocommit=True) as connection:
        exists = connection.execute(
            "SELECT to_regclass('public.admin_users') IS NOT NULL"
        ).fetchone()[0]
        if not exists:
            connection.execute(sql, prepare=False)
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

        assert get_admin_by_email(
            connection,
            email=f"missing-{uuid4()}@example.com",
        ) is None

        with pytest.raises(UniqueViolation):
            create_admin_user(
                connection,
                email=email.lower(),
                password_hash=encoded,
            )
        connection.rollback()


def test_admin_repository_rejects_non_argon2id_hash():
    from app.security.admin_repository import _validate_password_hash

    with pytest.raises(ValueError, match="Argon2id"):
        _validate_password_hash("plaintext-is-never-accepted")



def _create_totp_enabled_admin(database_url):
    email = f"totp-{uuid4()}@example.com"
    encoded = hash_password("correct horse battery staple 2026")
    with psycopg.connect(database_url) as connection:
        admin = create_admin_user(
            connection,
            email=email,
            password_hash=encoded,
        )
        connection.execute(
            "UPDATE admin_users SET status = 'active' WHERE id = %s",
            (admin.id,),
        )
        connection.execute(
            """
            INSERT INTO admin_mfa
                (admin_user_id, totp_secret_ciphertext, totp_enabled_at)
            VALUES (%s, %s, now())
            """,
            (admin.id, b"test-only-encrypted-secret-placeholder"),
        )
    return admin.id


def test_totp_step_can_only_be_consumed_once_and_must_increase(migrated_database):
    admin_id = _create_totp_enabled_admin(migrated_database)

    with psycopg.connect(migrated_database) as connection:
        assert consume_totp_step(
            connection, admin_user_id=admin_id, matched_step=100
        ) is True
        connection.commit()

        assert consume_totp_step(
            connection, admin_user_id=admin_id, matched_step=100
        ) is False
        assert consume_totp_step(
            connection, admin_user_id=admin_id, matched_step=99
        ) is False
        assert consume_totp_step(
            connection, admin_user_id=admin_id, matched_step=101
        ) is True
        connection.commit()


def test_totp_step_rejects_missing_or_disabled_mfa(migrated_database):
    admin_id = _create_totp_enabled_admin(migrated_database)
    missing_id = uuid4()

    with psycopg.connect(migrated_database) as connection:
        assert consume_totp_step(
            connection, admin_user_id=missing_id, matched_step=200
        ) is False
        connection.execute(
            """
            UPDATE admin_mfa
            SET totp_enabled_at = NULL, totp_secret_ciphertext = NULL
            WHERE admin_user_id = %s
            """,
            (admin_id,),
        )
        assert consume_totp_step(
            connection, admin_user_id=admin_id, matched_step=200
        ) is False
        connection.commit()


def test_concurrent_totp_replay_is_accepted_exactly_once(migrated_database):
    admin_id = _create_totp_enabled_admin(migrated_database)
    barrier = Barrier(2)

    def attempt():
        with psycopg.connect(migrated_database) as connection:
            barrier.wait(timeout=10)
            accepted = consume_totp_step(
                connection, admin_user_id=admin_id, matched_step=300
            )
            connection.commit()
            return accepted

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(lambda _: attempt(), range(2)))

    assert sorted(results) == [False, True]


def test_totp_step_rejects_invalid_values(migrated_database):
    admin_id = uuid4()
    with psycopg.connect(migrated_database) as connection:
        with pytest.raises(TypeError, match="integer"):
            consume_totp_step(
                connection, admin_user_id=admin_id, matched_step=True
            )
        with pytest.raises(ValueError, match="non-negative"):
            consume_totp_step(
                connection, admin_user_id=admin_id, matched_step=-1
            )


def test_recovery_code_hash_is_single_use(migrated_database):
    admin_id = _create_totp_enabled_admin(migrated_database)
    digest = b"r" * 32

    with psycopg.connect(migrated_database) as connection:
        store_recovery_code_hash(
            connection, admin_user_id=admin_id, code_hash=digest
        )
        connection.commit()

        assert consume_recovery_code(
            connection, admin_user_id=admin_id, code_hash=digest
        ) is True
        connection.commit()
        assert consume_recovery_code(
            connection, admin_user_id=admin_id, code_hash=digest
        ) is False
        assert consume_recovery_code(
            connection, admin_user_id=uuid4(), code_hash=digest
        ) is False
        connection.commit()


def test_concurrent_recovery_code_replay_is_accepted_exactly_once(migrated_database):
    admin_id = _create_totp_enabled_admin(migrated_database)
    digest = b"c" * 32
    with psycopg.connect(migrated_database) as connection:
        store_recovery_code_hash(
            connection, admin_user_id=admin_id, code_hash=digest
        )

    barrier = Barrier(2)

    def attempt():
        with psycopg.connect(migrated_database) as connection:
            barrier.wait(timeout=10)
            accepted = consume_recovery_code(
                connection, admin_user_id=admin_id, code_hash=digest
            )
            connection.commit()
            return accepted

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(lambda _: attempt(), range(2)))
    assert sorted(results) == [False, True]


def test_recovery_code_hash_validation(migrated_database):
    with psycopg.connect(migrated_database) as connection:
        with pytest.raises(ValueError, match="32 bytes"):
            store_recovery_code_hash(
                connection, admin_user_id=uuid4(), code_hash=b"short"
            )
        with pytest.raises(ValueError, match="32 bytes"):
            consume_recovery_code(
                connection, admin_user_id=uuid4(), code_hash=b"short"
            )
