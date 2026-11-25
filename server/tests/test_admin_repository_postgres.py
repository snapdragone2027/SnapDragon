"""PostgreSQL integration tests for the administrator repository."""

import os
from pathlib import Path
from uuid import uuid4

import psycopg
import pytest
from psycopg.errors import UniqueViolation

from app.security.admin_repository import create_admin_user, get_admin_by_email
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
