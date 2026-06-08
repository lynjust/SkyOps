import pytest

from app.agents.mission_planning_agent import MissionPlanningAgent


@pytest.mark.asyncio
async def test_mission_planning_agent_generates_route_plan() -> None:
    result = await MissionPlanningAgent().run({"message": "明天上午9点巡检A区光伏板，飞行高度80米", "site_id": "solar_site_A"})
    assert result["mission_plan_id"] == "plan_001"
    assert result["route_type"] == "survey_grid"
    assert result["altitude_m"] == 80
    assert result["waypoint_count"] >= 8
    assert result["approval_required"] is True


@pytest.mark.asyncio
async def test_mission_planning_agent_returns_plan_first_qgc_review_artifacts() -> None:
    result = await MissionPlanningAgent().run({"message": "规划A区光伏巡检航线，高度80米", "site_id": "solar_site_A"})

    assert result["route_type"] == "survey_grid"
    assert result["mission_spec"]["site_id"] == "solar_site_A"
    assert result["validation"]["status"] in {"passed", "needs_review"}
    assert result["qgc_plan"]["fileType"] == "Plan"
    assert result["qgc_plan_review_required"] is True
    assert result["camera_actions"]
    assert result["gimbal_actions"][0]["type"] == "gimbal_pitch"
    assert result["geofence"]["polygons"][0]["inclusion"] is True
