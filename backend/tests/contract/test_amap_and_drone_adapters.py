import pytest

from app.drone.state import DroneStateManager
from app.drone.udp_bridge import DroneUDPBridge
from app.mcp.gateway import mcp_gateway
from app.llm_tools.mcp_tools.amap_tools import extract_wind_level


def test_extract_wind_level_handles_chinese_ranges() -> None:
    assert extract_wind_level("3级") == 3
    assert extract_wind_level("5-6级") == 6
    assert extract_wind_level("微风") == 0


def test_drone_state_manager_updates_from_telemetry() -> None:
    manager = DroneStateManager()
    manager.update_from_telemetry({"battery_percent": 32, "link_quality": 61, "altitude_m": 80, "distance_to_home_m": 2300})
    snapshot = manager.snapshot()
    assert snapshot["battery"] == 32
    assert snapshot["signal"] == 61
    assert snapshot["altitude"] == 80
    assert snapshot["distance"] == 2300


def test_udp_bridge_empty_command_does_not_send() -> None:
    bridge = DroneUDPBridge(host="127.0.0.1", port=9)
    result = bridge.send_command(None, {})
    assert result["ok"] is False
    assert result["error"] == "EMPTY_COMMAND"


@pytest.mark.asyncio
async def test_amap_tools_are_registered_and_audited_without_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("AMAP_MAPS_API_KEY", raising=False)
    result = await mcp_gateway.call_tool("test_agent", "safety.weather_flyability", {"city": "北京", "date": "2026-05-24"})
    assert result.status == "success"
    assert result.data["status"] == "failed"
    assert "AMAP_MAPS_API_KEY" in result.data["error"]


@pytest.mark.asyncio
async def test_vehicle_state_includes_runtime_snapshot() -> None:
    result = await mcp_gateway.call_tool("test_agent", "drone.get_vehicle_state", {"drone_id": "uav_001"})
    assert result.status == "success"
    assert "runtime_state" in result.data
