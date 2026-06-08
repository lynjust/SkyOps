import pytest

from app.mcp.gateway import mcp_gateway
from app.repositories.in_memory import audit_repo


@pytest.mark.asyncio
async def test_safety_critical_tool_requires_approval_and_audit_log() -> None:
    result = await mcp_gateway.call_tool("test_agent", "drone.execute_guarded_command", {"action_summary": "return to home", "risk_level": "high"})
    assert result.status == "approval_required"
    assert result.approval_id is not None
    assert any(log.tool_name == "drone.execute_guarded_command" and log.approval_id == result.approval_id for log in audit_repo.list())
