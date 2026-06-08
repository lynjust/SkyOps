from fastapi.testclient import TestClient

from app.main import app


def test_dashboard_summary_endpoint() -> None:
    response = TestClient(app).get("/api/dashboard/summary")
    assert response.status_code == 200
    data = response.json()
    assert "active_missions" in data
    assert "recent_missions" in data
