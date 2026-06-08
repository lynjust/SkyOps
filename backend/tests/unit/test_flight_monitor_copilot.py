import pytest

from app.agents.flight_monitor_copilot import FlightMonitorCopilot


@pytest.mark.asyncio
async def test_flight_monitor_recommends_return_home_for_low_battery() -> None:
    result = await FlightMonitorCopilot().run({"battery_percent": 32, "distance_to_home_m": 2300, "wind_speed_mps": 8.5, "link_quality": 72})
    assert result["risk_level"] == "high"
    assert result["recommended_action"] == "return_to_home"
    assert result["approval_required"] is True
