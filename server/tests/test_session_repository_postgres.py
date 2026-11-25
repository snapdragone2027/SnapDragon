"""PostgreSQL integration tests for administrator refresh sessions."""

import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4

import psycopg
import pytest

from app.security.admin_repository import create_admin_user
from app.security.passwords import hash_password
from app.security.session_repository import (
    create_session,
    revoke_all_admin_sessions,
    revoke_session,
    rotate_refresh_session,
)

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


def _active_admin(connection):
    admin = create_admin_user(
        connection,
        email=f"session-{uuid4()}@example.com",
        password_hash=hash_password("correct horse battery staple 2026"),
    )
    connection.execute(
        "UPDATE admin_users SET status = 'active' WHERE id = %s",
        (admin.id,),
    )
    return admin.id


def _trusted_device(connection, admin_id):
    device_id = uuid4()
    connection.execute(
        """
        INSERT INTO admin_devices
            (id, admin_user_id, device_label, public_key, key_algorithm)
        VALUES (%s, %s, 'CI test device', %s, 'Ed25519')
        """,
        (device_id, admin_id, b"p" * 32),
    )
    return device_id


def test_session_creation_and_refresh_rotation(migrated_database):
    old_hash, new_hash = b"a" * 32, b"b" * 32
    with psycopg.connect(migrated_database) as connection:
        admin_id = _active_admin(connection)
        device_id = _trusted_device(connection, admin_id)
        old_id = create_session(
            connection,
            admin_user_id=admin_id,
            device_id=device_id,
            token_hash=old_hash,
            expires_at=datetime.now(timezone.utc) + timedelta(days=1),
        )
        connection.commit()

        new_id = rotate_refresh_session(
            connection,
            token_hash=old_hash,
            replacement_token_hash=new_hash,
            replacement_expires_at=datetime.now(timezone.utc) + timedelta(days=1),
        )
        assert new_id is not None and new_id != old_id
        connection.commit()

        old = connection.execute(
            "SELECT revoked_at, replaced_by_session_id FROM admin_sessions WHERE id = %s",
            (old_id,),
        ).fetchone()
        assert old[0] is not None and old[1] == new_id
        assert connection.execute(
            "SELECT revoked_at FROM admin_sessions WHERE id = %s",
            (new_id,),
        ).fetchone()[0] is None


def test_refresh_token_replay_revokes_entire_session_family(migrated_database):
    old_hash, new_hash = b"c" * 32, b"d" * 32
    with psycopg.connect(migrated_database) as connection:
        admin_id = _active_admin(connection)
        device_id = _trusted_device(connection, admin_id)
        create_session(
            connection,
            admin_user_id=admin_id,
            device_id=device_id,
            token_hash=old_hash,
            expires_at=datetime.now(timezone.utc) + timedelta(days=1),
        )
        connection.commit()
        replacement_id = rotate_refresh_session(
            connection,
            token_hash=old_hash,
            replacement_token_hash=new_hash,
            replacement_expires_at=datetime.now(timezone.utc) + timedelta(days=1),
        )
        connection.commit()
        assert replacement_id is not None

        assert rotate_refresh_session(
            connection,
            token_hash=old_hash,
            replacement_token_hash=b"e" * 32,
            replacement_expires_at=datetime.now(timezone.utc) + timedelta(days=1),
        ) is None
        connection.commit()
        revoked_at = connection.execute(
            "SELECT revoked_at FROM admin_sessions WHERE id = %s",
            (replacement_id,),
        ).fetchone()[0]
        assert revoked_at is not None


def test_session_revocation_is_idempotent_and_admin_wide(migrated_database):
    with psycopg.connect(migrated_database) as connection:
        admin_id = _active_admin(connection)
        device_id = _trusted_device(connection, admin_id)
        first = create_session(
            connection,
            admin_user_id=admin_id,
            device_id=device_id,
            token_hash=b"f" * 32,
            expires_at=datetime.now(timezone.utc) + timedelta(days=1),
        )
        create_session(
            connection,
            admin_user_id=admin_id,
            device_id=device_id,
            token_hash=b"g" * 32,
            expires_at=datetime.now(timezone.utc) + timedelta(days=1),
        )
        connection.commit()

        assert revoke_session(connection, session_id=first) is True
        assert revoke_session(connection, session_id=first) is False
        assert revoke_all_admin_sessions(connection, admin_user_id=admin_id) == 1
        connection.commit()


def test_sessions_cannot_be_created_for_pending_admin(migrated_database):
    with psycopg.connect(migrated_database) as connection:
        admin = create_admin_user(
            connection,
            email=f"pending-{uuid4()}@example.com",
            password_hash=hash_password("correct horse battery staple 2026"),
        )
        with pytest.raises(ValueError, match="not active"):
            create_session(
                connection,
                admin_user_id=admin.id,
                device_id=uuid4(),
                token_hash=b"h" * 32,
                expires_at=datetime.now(timezone.utc) + timedelta(days=1),
            )
