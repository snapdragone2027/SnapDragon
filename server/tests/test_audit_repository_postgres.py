"""PostgreSQL integration tests for append-only administrator audit events."""
import os
from pathlib import Path
from uuid import uuid4

import psycopg
import pytest
from psycopg.errors import RaiseException

from app.security.audit_repository import record_admin_audit_event

DATABASE_URL = os.getenv("SNAPDRAGON_TEST_DATABASE_URL")


@pytest.fixture
def migrated_database():
    if not DATABASE_URL:
        pytest.skip("PostgreSQL test database is not configured")
    migration = Path(__file__).parents[1] / "migrations" / "0001_admin_foundation.sql"
    with psycopg.connect(DATABASE_URL, autocommit=True) as connection:
        exists = connection.execute(
            "SELECT to_regclass('public.admin_audit_events') IS NOT NULL"
        ).fetchone()[0]
        if not exists:
            connection.execute(migration.read_text(encoding="utf-8"), prepare=False)
    return DATABASE_URL


def test_audit_event_is_written_with_json_details(migrated_database):
    request_id = uuid4()
    with psycopg.connect(migrated_database) as connection:
        event_id = record_admin_audit_event(
            connection,
            action="admin.login",
            resource_type="admin_session",
            outcome="success",
            request_id=request_id,
            source_ip="192.0.2.10",
            details={"method": "password_totp_device", "risk": "normal"},
        )
        row = connection.execute(
            """
            SELECT action, resource_type, outcome, request_id, source_ip, details
            FROM admin_audit_events WHERE event_id = %s
            """,
            (event_id,),
        ).fetchone()
        assert row == (
            "admin.login", "admin_session", "success", request_id,
            row[4], {"method": "password_totp_device", "risk": "normal"},
        )
        assert str(row[4]) == "192.0.2.10"


def test_audit_events_reject_update_and_delete(migrated_database):
    with psycopg.connect(migrated_database) as connection:
        event_id = record_admin_audit_event(
            connection,
            action="admin.login",
            resource_type="admin_session",
            outcome="denied",
        )
        connection.commit()
        with pytest.raises(RaiseException, match="append-only"):
            connection.execute(
                "UPDATE admin_audit_events SET outcome = 'success' WHERE event_id = %s",
                (event_id,),
            )
        connection.rollback()
        with pytest.raises(RaiseException, match="append-only"):
            connection.execute(
                "DELETE FROM admin_audit_events WHERE event_id = %s",
                (event_id,),
            )


def test_audit_events_reject_truncate(migrated_database):
    with psycopg.connect(migrated_database) as connection:
        with pytest.raises(RaiseException, match="append-only"):
            connection.execute("TRUNCATE TABLE admin_audit_events")
        connection.rollback()


def test_audit_repository_rejects_invalid_metadata():
    class NoDatabase:
        def execute(self, *args, **kwargs):
            raise AssertionError("validation must happen before database access")

    with pytest.raises(ValueError, match="outcome"):
        record_admin_audit_event(
            NoDatabase(), action="login", resource_type="session", outcome="maybe"
        )
    with pytest.raises(TypeError, match="details"):
        record_admin_audit_event(
            NoDatabase(), action="login", resource_type="session",
            outcome="failure", details=["not", "an object"],
        )
