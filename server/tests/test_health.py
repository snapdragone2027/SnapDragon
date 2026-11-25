from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health_endpoint_returns_service_status() -> None:
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "service": "snapdragon-api"}


def test_admin_routes_are_not_accidentally_exposed() -> None:
    response = client.get("/v1/admin/overview")

    assert response.status_code == 404
