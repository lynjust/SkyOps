from fastapi.testclient import TestClient

from app.main import app


def test_qgc_plan_export_endpoint_returns_plan_attachment() -> None:
    response = TestClient(app).post(
        "/api/missions/qgc-plan/export",
        json={"site_id": "solar_site_A", "mission_id": "endpoint_test", "altitude_m": 80, "mission_type": "solar_inspection"},
    )

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/json")
    assert response.headers["x-skyops-plan-stage"] == "plan-first-manual-review"
    assert "endpoint_test.plan" in response.headers["content-disposition"]
    payload = response.json()
    assert payload["fileType"] == "Plan"
    assert payload["mission"]["items"]
    assert payload["geoFence"]["polygons"]
    assert payload["rallyPoints"]["points"]
