"""App boots and the liveness route does not need a database."""

from fastapi.testclient import TestClient

from app.main import app


def test_live_and_login_page() -> None:
    client = TestClient(app)
    live = client.get("/health/live")
    assert live.status_code == 200
    assert live.json()["status"] == "healthy"

    page = client.get("/")
    assert page.status_code == 200
    assert "City Care" in page.text

    ready = client.get("/health/ready")
    assert ready.status_code == 200
    assert ready.json()["status"] in {"ready", "degraded"}
