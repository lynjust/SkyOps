import pytest

from app.agents.report_agent import ReportAgent


@pytest.mark.asyncio
async def test_report_agent_generates_draft() -> None:
    result = await ReportAgent().run({"flight_id": "flight_001"})
    assert result["report_id"] == "report_001"
    assert result["status"] == "draft"
    assert "巡检" in result["summary"]