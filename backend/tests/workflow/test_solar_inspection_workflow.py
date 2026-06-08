import pytest

from app.agents.orchestrator import orchestrator


@pytest.mark.asyncio
async def test_solar_inspection_workflow_runs_end_to_end() -> None:
    result = await orchestrator.run_workflow("solar_inspection", {"message": "明天上午9点巡检A区光伏板，重点检查热斑和遮挡，飞行高度80米。", "site_id": "solar_site_A"})
    assert result["mission_plan"]["mission_plan_id"] == "plan_001"
    assert result["preflight_check"]["status"] == "passed"
    assert result["findings"]
    assert result["report"]["status"] == "draft"
