"""Incident-response specialist agent.

English interview note:
- This agent maps an abnormal event, such as low battery or lost link, to a
  safe operating procedure.
- When the procedure implies a guarded drone action, it calls
  ``drone.execute_guarded_command`` through MCP. That tool creates an approval
  request; it does not execute real flight control in the MVP.

中文说明：
- 该 Agent 负责异常事件处置建议，例如低电量、链路丢失、弱 GPS。
- 如果建议涉及返航/降落等安全关键动作，只能通过 MCP 创建审批单，不能直接执行。
"""

from __future__ import annotations

from typing import Any

from app.agents.base_agent import BaseAgent
from app.mcp.gateway import mcp_gateway


class IncidentResponseAgent(BaseAgent):
    """Create operator-safe incident guidance and approval requests."""

    name = "incident_response_agent"

    async def run(self, context: dict[str, Any]) -> dict[str, Any]:
        """Return an incident procedure plus guarded-command approval status."""

        procedure = await mcp_gateway.call_tool(self.name, "safety.get_emergency_procedure", {"event_type": context.get("event_type", "low_battery")})
        approval = await mcp_gateway.call_tool(
            self.name,
            "drone.execute_guarded_command",
            {"action_summary": procedure.data["procedure"], "risk_level": context.get("risk_level", "high")},
        )
        tool_trace = [
            item.data["_tool_trace"]
            for item in (procedure, approval)
            if isinstance(item.data.get("_tool_trace"), dict)
        ]
        return {**procedure.data, "approval_id": approval.approval_id, "tool_status": approval.status, "_tool_trace": tool_trace}
