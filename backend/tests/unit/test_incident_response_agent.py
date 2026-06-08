import pytest

from app.agents.incident_response_agent import IncidentResponseAgent


@pytest.mark.asyncio
async def test_incident_response_creates_approval_for_guarded_action() -> None:
    result = await IncidentResponseAgent().run({"event_type": "low_battery", "risk_level": "high"})
    assert result["approval_required"] is True
    assert result["tool_status"] == "approval_required"
    assert result["approval_id"].startswith("appr_")
