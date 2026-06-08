import pytest

from app.scenario.runner import run


@pytest.mark.asyncio
async def test_low_battery_scenario_recommends_return_to_home() -> None:
    result = await run("../scenarios/solar_low_battery.yaml")
    assert result["final"]["risk_level"] == result["expected"]["risk_level"]
    assert result["final"]["recommended_action"] == result["expected"]["recommended_action"]
    assert result["final"]["approval_required"] is True
