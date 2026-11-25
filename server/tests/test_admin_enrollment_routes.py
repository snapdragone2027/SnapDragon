from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.database import get_database_connection
from app.admin_enrollment_routes import router
import app.admin_enrollment_routes as routes


def _client(connection, redis):
    app = FastAPI()
    app.include_router(router)

    def db_override():
        yield connection

    def redis_override():
        yield redis

    app.dependency_overrides[get_database_connection] = db_override
    app.dependency_overrides[routes._redis_dependency] = redis_override
    return TestClient(app)


def test_pending_enrollment_challenge_can_be_renewed(monkeypatch):
    connection = MagicMock()
    redis = MagicMock()
    admin_id = uuid4()
    device_id = uuid4()
    challenge = SimpleNamespace(
        id=uuid4(),
        nonce=b"n" * 32,
        expires_at=datetime(2026, 11, 25, tzinfo=timezone.utc),
    )
    connection.execute.return_value.fetchone.return_value = (1,)
    monkeypatch.setattr(routes, "_security_secret", lambda: b"s" * 32)
    monkeypatch.setattr(routes, "_rate_limit", lambda *a, **k: None)
    monkeypatch.setattr(routes, "issue_challenge", lambda *a, **k: challenge)
    monkeypatch.setattr(routes, "record_admin_audit_event", lambda *a, **k: uuid4())

    response = _client(connection, redis).post(
        "/admin/enrollment/challenge",
        json={"admin_user_id": str(admin_id), "device_id": str(device_id)},
    )

    assert response.status_code == 200
    assert response.json()["challenge_id"] == str(challenge.id)
    assert len(response.json()["challenge_nonce"]) == 43
    connection.commit.assert_called_once()
    connection.rollback.assert_not_called()


def test_enrollment_challenge_renewal_rejects_ineligible_account(monkeypatch):
    connection = MagicMock()
    redis = MagicMock()
    connection.execute.return_value.fetchone.return_value = None
    monkeypatch.setattr(routes, "_security_secret", lambda: b"s" * 32)
    monkeypatch.setattr(routes, "_rate_limit", lambda *a, **k: None)
    issue = MagicMock()
    monkeypatch.setattr(routes, "issue_challenge", issue)

    response = _client(connection, redis).post(
        "/admin/enrollment/challenge",
        json={"admin_user_id": str(uuid4()), "device_id": str(uuid4())},
    )

    assert response.status_code == 401
    issue.assert_not_called()
    connection.rollback.assert_called_once()
    connection.commit.assert_not_called()
