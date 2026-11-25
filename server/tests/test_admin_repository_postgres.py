"""PostgreSQL integration tests for the administrator repository."""

import os
from uuid import uuid4

import psycopg
import pytest
from psycopg.errors import UniqueViolation

from app.security.admin_repository import create_admin_user, get_admin_by_email
from app.security.passwords import hash_password


DATABASE_URL = os.getenv("SNAPDRAGON_TEST_DATABASE_URL")


@pytest.mark.skipif(not DATABASE_URL, reason="PostgreSQL test database is not configured")
def test_admin_repository_creates_pending_user_and_normalizes_email():
    email = f"Admin-{uuid4()}@Example.com"
    encoded = hash_password("correct horse battery staple 2026")

    with psycopg.connect(DATABASE_URL) as connection:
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
    with pytest.raises(ValueError, match="Argon2id"):
        from app.security.admin_repository import _validate_password_hash

        _validate_password_hash("plaintext-is-never-accepted")
