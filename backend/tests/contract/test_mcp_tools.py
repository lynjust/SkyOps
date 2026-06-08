import pytest

from app.mcp.gateway import mcp_gateway


@pytest.mark.asyncio
async def test_mcp_tools_list_and_route_generation_contract() -> None:
    tools = mcp_gateway.list_tools()
    assert any(tool["name"] == "mission.generate_coverage_route" for tool in tools)
    assert all("description" in tool for tool in tools)
    result = await mcp_gateway.call_tool("test_agent", "mission.generate_coverage_route", {"altitude_m": 80})
    assert result.status == "success"
    assert result.data["waypoint_count"] == 42


@pytest.mark.asyncio
async def test_planned_tool_returns_structured_stub_contract() -> None:
    result = await mcp_gateway.call_tool("test_agent", "mission.generate_corridor_scan", {"site_id": "corridor_A"})

    assert result.status == "success"
    assert result.data["implemented"] is False
    assert result.data["implementation_status"] == "stub"
    assert result.data["category"] == "mission"


@pytest.mark.asyncio
async def test_safety_critical_planned_tool_requires_approval_before_stub_execution() -> None:
    result = await mcp_gateway.call_tool("test_agent", "mission.request_plan_upload", {"mission_id": "mission_001"})

    assert result.status == "approval_required"
    assert result.approval_id


@pytest.mark.asyncio
async def test_plan_first_tools_generate_valid_qgc_plan_contract() -> None:
    spec = await mcp_gateway.call_tool("mission_planning_agent", "mission.build_mission_spec", {"site_id": "solar_site_A", "altitude_m": 80})
    grid = await mcp_gateway.call_tool("mission_planning_agent", "mission.generate_survey_grid", {"mission_spec": spec.data})
    geofence = await mcp_gateway.call_tool("mission_planning_agent", "safety.generate_geofence", {"mission_spec": spec.data})
    rally = await mcp_gateway.call_tool("mission_planning_agent", "safety.generate_rally_points", {"mission_spec": spec.data})
    validation = await mcp_gateway.call_tool("mission_planning_agent", "mission.validate_mission_items", {"mission_spec": spec.data, "waypoints": grid.data["waypoints"]})
    exported = await mcp_gateway.call_tool(
        "mission_planning_agent",
        "qgc.plan.export_plan_file",
        {"mission_spec": spec.data, "waypoints": grid.data["waypoints"], "geofence": geofence.data["geofence"], "rally_points": rally.data["rally_points"]},
    )
    parsed = await mcp_gateway.call_tool("mission_planning_agent", "qgc.plan.parse_plan_file", {"plan_json": exported.data["plan_json"]})

    assert spec.status == "success"
    assert grid.data["route_type"] == "survey_grid"
    assert validation.data["status"] in {"passed", "needs_review"}
    assert exported.data["plan_json"]["fileType"] == "Plan"
    assert exported.data["plan_json"]["mission"]["items"][0]["type"] == "SimpleItem"
    assert parsed.data["item_count"] == exported.data["item_count"]


@pytest.mark.asyncio
async def test_plan_first_validation_blocks_outside_geofence_and_battery_overrun() -> None:
    spec = await mcp_gateway.call_tool("mission_planning_agent", "mission.build_mission_spec", {"site_id": "solar_site_A", "altitude_m": 80})
    outside = [{"lat": 32.0, "lng": 122.0, "alt": 80, "seq": 0}]
    validation = await mcp_gateway.call_tool(
        "mission_planning_agent",
        "mission.validate_mission_items",
        {"mission_spec": spec.data, "waypoints": outside, "battery_available_percent": 10},
    )

    assert validation.data["valid"] is False
    assert validation.data["status"] == "failed"
    assert any("outside" in item for item in validation.data["violations"])
