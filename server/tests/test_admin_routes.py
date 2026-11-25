from fastapi import FastAPI
from fastapi.testclient import TestClient
from uuid import uuid4

from app.admin_routes import router
from app.database import get_database_connection
import app.admin_routes as admin_routes
from app.security.access_tokens import AccessPrincipal
from app.security.authentication import AuthenticationError


def _app_with_connection(connection):
    app = FastAPI()
    app.include_router(router)

    def override_connection():
        yield connection

    app.dependency_overrides[get_database_connection] = override_connection
    return app


def test_admin_me_requires_bearer_authentication(monkeypatch):
    connection = object()

    def reject(*args, **kwargs):
        raise AuthenticationError("invalid")

    monkeypatch.setattr(admin_routes, "require_admin_principal", reject)
    response = TestClient(_app_with_connection(connection)).get("/admin/me")

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"
    assert response.json()["detail"] == "Administrator authentication required"


def test_admin_me_returns_only_database_authenticated_identity(monkeypatch):
    principal = AccessPrincipal(uuid4(), uuid4(), uuid4())
    monkeypatch.setattr(
        admin_routes,
        "require_admin_principal",
        lambda connection, **kwargs: principal,
    )
    response = TestClient(_app_with_connection(object())).get(
        "/admin/me", headers={"Authorization": "Bearer sd_at_" + "x" * 43}
    )

    assert response.status_code == 200
    assert response.json() == {
        "admin_user_id": str(principal.admin_user_id),
        "session_id": str(principal.session_id),
        "device_id": str(principal.device_id),
        "role": "platform_admin",
    }
