import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import app

client = TestClient(app)


def test_health_endpoint_returns_service_status() -> None:
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "service": "snapdragon-api"}


def test_admin_routes_are_not_accidentally_exposed() -> None:
    response = client.get("/v1/admin/overview")

    assert response.status_code == 404


def test_security_headers_are_present() -> None:
    response = client.get("/health")

    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-Frame-Options"] == "DENY"
    assert response.headers["Referrer-Policy"] == "no-referrer"
    assert response.headers["Cache-Control"] == "no-store"


def test_production_requires_trusted_hosts(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SNAPDRAGON_ENV", "production")
    monkeypatch.delenv("SNAPDRAGON_TRUSTED_HOSTS", raising=False)

    with pytest.raises(RuntimeError, match="TRUSTED_HOSTS"):
        Settings.from_env()


def test_wildcard_cors_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SNAPDRAGON_ENV", "staging")
    monkeypatch.setenv("SNAPDRAGON_CORS_ORIGINS", "*")

    with pytest.raises(RuntimeError, match="Wildcard CORS"):
        Settings.from_env()


def test_non_https_cors_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SNAPDRAGON_ENV", "staging")
    monkeypatch.setenv("SNAPDRAGON_CORS_ORIGINS", "http://admin.example.com")

    with pytest.raises(RuntimeError, match="HTTPS"):
        Settings.from_env()
