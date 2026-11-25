from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.database import get_database_connection
from app.runtime_security import get_redis_client
from app.admin_auth_routes import router
import app.admin_auth_routes as routes


def _client(connection):
    app = FastAPI()
    app.include_router(router)

    def db_override():
        yield connection

    def redis_override():
        yield MagicMock()

    app.dependency_overrides[get_database_connection] = db_override
    app.dependency_overrides[get_redis_client] = redis_override
    return TestClient(app)


def test_login_challenge_is_short_lived_and_committed(monkeypatch):
    connection = MagicMock()
    admin = SimpleNamespace(id=uuid4(), status="active")
    challenge = SimpleNamespace(
        id=uuid4(), nonce=b"n" * 32,
        expires_at=datetime(2026, 11, 25, tzinfo=timezone.utc),
    )
    monkeypatch.setattr(routes, "get_rate_limit_secret", lambda: b"s" * 32)
    monkeypatch.setattr(routes, "_throttle", lambda *a, **k: None)
    monkeypatch.setattr(routes, "get_admin_by_email", lambda *a, **k: admin)
    monkeypatch.setattr(routes, "issue_challenge", lambda *a, **k: challenge)

    response = _client(connection).post(
        "/admin/auth/challenge",
        json={"email": "ADMIN@example.test", "device_id": str(uuid4())},
    )

    assert response.status_code == 200
    assert response.json()["challenge_id"] == str(challenge.id)
    assert len(response.json()["nonce"]) == 43
    connection.commit.assert_called_once()


def test_login_commits_before_returning_credentials(monkeypatch):
    connection = MagicMock()
    credentials = SimpleNamespace(
        access_token="sd_at_access",
        access_expires_at=datetime(2026, 11, 25, tzinfo=timezone.utc),
        refresh_token="sd_rt_refresh",
        refresh_expires_at=datetime(2026, 12, 9, tzinfo=timezone.utc),
        session_id=uuid4(),
    )
    monkeypatch.setattr(routes, "decode_nonce", lambda value: b"n" * 32)
    monkeypatch.setattr(routes, "_decode_signature", lambda value: b"x" * 64)
    monkeypatch.setattr(routes, "get_rate_limit_secret", lambda: b"r" * 32)
    monkeypatch.setattr(routes, "get_mfa_encryption_key", lambda: b"m" * 32)
    monkeypatch.setattr(routes, "login_and_issue_credentials", lambda *a, **k: credentials)

    response = _client(connection).post(
        "/admin/auth/login",
        json={
            "email": "admin@example.test",
            "password": "a-long-password-value",
            "totp_code": "123456",
            "device_id": str(uuid4()),
            "challenge_id": str(uuid4()),
            "challenge_nonce": "n" * 43,
            "device_signature": "s" * 86,
        },
    )

    assert response.status_code == 200
    assert response.json()["access_token"] == credentials.access_token
    connection.commit.assert_called_once()
    connection.rollback.assert_not_called()


def test_rejected_login_rolls_back_and_returns_generic_error(monkeypatch):
    from app.security.admin_login import AdminLoginDenied

    connection = MagicMock()
    monkeypatch.setattr(routes, "decode_nonce", lambda value: b"n" * 32)
    monkeypatch.setattr(routes, "_decode_signature", lambda value: b"x" * 64)
    monkeypatch.setattr(routes, "get_rate_limit_secret", lambda: b"r" * 32)
    monkeypatch.setattr(routes, "get_mfa_encryption_key", lambda: b"m" * 32)

    def reject(*args, **kwargs):
        raise AdminLoginDenied("factor mismatch")

    monkeypatch.setattr(routes, "login_and_issue_credentials", reject)
    response = _client(connection).post(
        "/admin/auth/login",
        json={
            "email": "admin@example.test",
            "password": "a-long-password-value",
            "totp_code": "123456",
            "device_id": str(uuid4()),
            "challenge_id": str(uuid4()),
            "challenge_nonce": "n" * 43,
            "device_signature": "s" * 86,
        },
    )

    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid administrator credentials"
    connection.rollback.assert_called_once()
    connection.commit.assert_not_called()
