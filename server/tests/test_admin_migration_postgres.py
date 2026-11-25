"""Integration checks for the initial PostgreSQL schema migration."""

import os
from pathlib import Path
from uuid import uuid4

import psycopg
import pytest


DATABASE_URL = os.getenv("SNAPDRAGON_TEST_DATABASE_URL")


@pytest.mark.skipif(not DATABASE_URL, reason="PostgreSQL test database is not configured")
def test_admin_foundation_migration_and_append_only_audit():
    migration = Path(__file__).parents[1] / "migrations" / "0001_admin_foundation.sql"
    sql = migration.read_text(encoding="utf-8")

    # The CI database is disposable. The migration owns its BEGIN/COMMIT boundary.
    with psycopg.connect(DATABASE_URL, autocommit=True) as connection:
        connection.execute(sql, prepare=False)

        expected_tables = {
            "admin_users",
            "admin_mfa",
            "admin_recovery_codes",
            "admin_devices",
            "admin_sessions",
            "admin_challenges",
            "admin_audit_events",
        }
        actual_tables = {
            row[0]
            for row in connection.execute(
                """
                SELECT table_name
                FROM information_schema.tables
                WHERE table_schema = 'public' AND table_type = 'BASE TABLE'
                """
            )
        }
        assert expected_tables <= actual_tables

        trigger_exists = connection.execute(
            """
            SELECT EXISTS (
                SELECT 1
                FROM pg_trigger
                WHERE tgname = 'admin_audit_events_no_update'
                  AND NOT tgisinternal
            )
            """
        ).fetchone()[0]
        assert trigger_exists

        event_id = uuid4()
        connection.execute(
            """
            INSERT INTO admin_audit_events
                (event_id, action, resource_type, outcome)
            VALUES (%s, 'migration_test', 'test', 'success')
            """,
            (event_id,),
        )

        with pytest.raises(psycopg.errors.RaiseException, match="append-only"):
            connection.execute(
                "UPDATE admin_audit_events SET action = 'tampered' WHERE event_id = %s",
                (event_id,),
            )

        with pytest.raises(psycopg.errors.RaiseException, match="append-only"):
            connection.execute(
                "DELETE FROM admin_audit_events WHERE event_id = %s",
                (event_id,),
            )
