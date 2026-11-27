"""Compare live administrator authorization decisions across PostgreSQL and D1."""
from __future__ import annotations

import hashlib
import os
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4

import psycopg
import pytest

DATABASE_URL = os.getenv("SNAPDRAGON_TEST_DATABASE_URL")


@pytest.mark.skipif(not DATABASE_URL, reason="PostgreSQL parity database is not configured")
def test_postgres_and_d1_authorization_decisions_match():
    from app.security.access_tokens import authenticate_access_token

    admin_id, device_id, session_id, token_id = (uuid4() for _ in range(4))
    token = "sd_at_" + ("A" * 43)
    token_hash = hashlib.sha256(token.encode("ascii")).digest()
    future = datetime.now(timezone.utc) + timedelta(days=30)
    past = datetime.now(timezone.utc) - timedelta(days=30)
    future_text = "2099-01-01T00:00:00.000Z"
    past_text = "2000-01-01T00:00:00.000Z"
    migrations = Path(__file__).parents[2] / "cloudflare" / "platform" / "migrations"
    d1 = sqlite3.connect(":memory:")
    d1.execute("PRAGMA foreign_keys=ON")
    for migration in sorted(migrations.glob("*.sql")):
        d1.executescript(migration.read_text(encoding="utf-8"))

    d1.execute("INSERT INTO platform_admins (admin_id,email,password_hash,status) VALUES (?,?,?,?)",
               (str(admin_id), "parity@example.invalid", "test-hash", "active"))
    d1.execute("INSERT INTO platform_admin_devices (device_id,admin_id,device_label,public_key,key_algorithm,last_seen_at) VALUES (?,?,?,?,?,?)",
               (str(device_id), str(admin_id), "parity device", bytes(32), "P-256", future_text))
    d1.execute("INSERT INTO platform_admin_refresh_sessions (session_id,admin_id,device_id,refresh_token_hash,family_id,expires_at) VALUES (?,?,?,?,?,?)",
               (str(session_id), str(admin_id), str(device_id), hashlib.sha256(b"refresh").digest(), str(uuid4()), future_text))
    d1.execute("INSERT INTO platform_admin_access_tokens (token_id,session_id,token_hash,expires_at) VALUES (?,?,?,?)",
               (str(token_id), str(session_id), token_hash, future_text))

    d1_query = """
        SELECT a.admin_id, a.email
        FROM platform_admin_access_tokens t
        JOIN platform_admin_refresh_sessions s ON s.session_id=t.session_id
        JOIN platform_admins a ON a.admin_id=s.admin_id
        JOIN platform_admin_devices d ON d.device_id=s.device_id
        WHERE t.token_hash=?1 AND t.expires_at>strftime('%Y-%m-%dT%H:%M:%fZ','now')
          AND s.revoked_at IS NULL AND s.expires_at>strftime('%Y-%m-%dT%H:%M:%fZ','now')
          AND d.revoked_at IS NULL AND a.status='active'
    """
    cases = [
        ("all factors active", "active", False, True, False, True),
        ("admin suspended", "suspended", False, True, False, False),
        ("session revoked", "active", True, True, False, False),
        ("session expired", "active", False, False, False, False),
        ("device revoked", "active", False, True, True, False),
        ("access token expired", "active", False, True, False, False),
    ]
    with psycopg.connect(DATABASE_URL) as pg:
        with pg.transaction():
            pg.execute("CREATE TEMP TABLE admin_users (id UUID PRIMARY KEY, status TEXT NOT NULL) ON COMMIT DROP")
            pg.execute("CREATE TEMP TABLE admin_devices (id UUID PRIMARY KEY, admin_user_id UUID NOT NULL, revoked_at TIMESTAMPTZ) ON COMMIT DROP")
            pg.execute("CREATE TEMP TABLE admin_sessions (id UUID PRIMARY KEY, admin_user_id UUID NOT NULL, device_id UUID NOT NULL, revoked_at TIMESTAMPTZ, expires_at TIMESTAMPTZ NOT NULL) ON COMMIT DROP")
            pg.execute("CREATE TEMP TABLE admin_access_tokens (id UUID PRIMARY KEY, session_id UUID NOT NULL, token_hash BYTEA NOT NULL, expires_at TIMESTAMPTZ NOT NULL) ON COMMIT DROP")
            pg.execute("INSERT INTO admin_users VALUES (%s,%s)", (admin_id, "active"))
            pg.execute("INSERT INTO admin_devices VALUES (%s,%s,NULL)", (device_id, admin_id))
            pg.execute("INSERT INTO admin_sessions VALUES (%s,%s,%s,NULL,%s)", (session_id, admin_id, device_id, future))
            pg.execute("INSERT INTO admin_access_tokens VALUES (%s,%s,%s,%s)", (token_id, session_id, token_hash, future))

            for name, admin_status, revoked, session_live, device_revoked, access_live in cases:
                pg.execute("UPDATE admin_users SET status=%s WHERE id=%s", (admin_status, admin_id))
                pg.execute("UPDATE admin_sessions SET revoked_at=%s, expires_at=%s WHERE id=%s",
                           (datetime.now(timezone.utc) if revoked else None, future if session_live else past, session_id))
                pg.execute("UPDATE admin_devices SET revoked_at=%s WHERE id=%s",
                           (datetime.now(timezone.utc) if device_revoked else None, device_id))
                pg.execute("UPDATE admin_access_tokens SET expires_at=%s WHERE id=%s",
                           (future if access_live else past, token_id))

                d1.execute("UPDATE platform_admins SET status=? WHERE admin_id=?", (admin_status, str(admin_id)))
                d1.execute("UPDATE platform_admin_refresh_sessions SET revoked_at=?,created_at=?,expires_at=? WHERE session_id=?",
                           (datetime.now(timezone.utc).isoformat() if revoked else None, "2026-01-01T00:00:00.000Z" if session_live else "1999-01-01T00:00:00.000Z", future_text if session_live else past_text, str(session_id)))
                d1.execute("UPDATE platform_admin_devices SET revoked_at=? WHERE device_id=?",
                           (datetime.now(timezone.utc).isoformat() if device_revoked else None, str(device_id)))
                d1.execute("UPDATE platform_admin_access_tokens SET created_at=?,expires_at=? WHERE token_id=?",
                           ("2026-01-01T00:00:00.000Z" if access_live else "1999-01-01T00:00:00.000Z", future_text if access_live else past_text, str(token_id)))

                pg_allowed = authenticate_access_token(pg, token=token) is not None
                d1_allowed = d1.execute(d1_query, (token_hash,)).fetchone() is not None
                assert pg_allowed == d1_allowed == (name == "all factors active"), name
    d1.close()
