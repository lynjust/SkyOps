import pytest

from app.agents.preflight_check_agent import PreflightCheckAgent


@pytest.mark.asyncio
async def test_preflight_check_agent_passes_mock_checks() -> None:
    result = await PreflightCheckAgent().run({"drone_id": "uav_001"})
    assert result["status"] == "passed"
    assert result["can_start_mission"] is True
    assert result["approval_required"] is True
