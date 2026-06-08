import pytest

from app.mcp.gateway import mcp_gateway


@pytest.mark.asyncio
async def test_arm_and_takeoff_is_blocked() -> None:
    result = await mcp_gateway.call_tool("test_agent", "drone.arm_and_takeoff", {})
    assert result.status == "blocked"


@pytest.mark.asyncio
async def test_override_geofence_is_blocked() -> None:
    result = await mcp_gateway.call_tool("test_agent", "safety.override_geofence", {})
    assert result.status == "blocked"
