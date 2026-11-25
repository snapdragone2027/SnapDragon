from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.database import get_database_connection
from app.admin_audit_routes import router
import app.admin_audit_routes as routes


def _client(connection):
    app = FastAPI()
    app.include_router(router)

    def db_override():
        yield connection

    app.dependency_overrides[get_database_connection] = db_override
    return TestClient(app)


def test_audit_page_requires_authenticated_admin(monkeypatch):
    connection = MagicMock()

    def reject(*args, **kwargs):
        raise routes.AuthenticationError("no session")

    monkeypatch.setattr(routes, "require_admin_principal", reject)
    response = _client(connection).get("/admin/audit")

    assert response.status_code == 401
    connection.execute.assert_not_called()


def test_audit_page_returns_bounded_metadata_only(monkeypatch):
    connection = MagicMock()
    event_id = uuid4()
    actor_id = uuid4()
    occurred_at = datetime(2026, 11, 25, tzinfo=timezone.utc)
    connection.execute.return_value.fetchall.return_value = [
        (event_id, actor_id, "admin.login", "session", "session-1", "success", occurred_at)
    ]
    monkeypatch.setattr(
        routes, "require_admin_principal",
        lambda *args, **kwargs: SimpleNamespace(admin_user_id=actor_id),
    )

    response = _client(connection).get(
        "/admin/audit?limit=25&offset=10",
        headers={"Authorization": "Bearer valid-test-token"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["limit"] == 25
    assert body["offset"] == 10
    assert body["events"][0]["event_id"] == str(event_id)
    assert "source_ip" not in body["events"][0]
    assert "details" not in body["events"][0]
    assert connection.execute.call_args.args[1] == (25, 10)


def test_audit_page_rejects_excessive_limit():
    response = _client(MagicMock()).get("/admin/audit?limit=1000")

    assert response.status_code == 422
