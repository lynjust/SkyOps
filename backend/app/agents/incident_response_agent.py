"""
SkyOps detailed comment: Defines a SkyOps agent module. The comments in this file explain the agent responsibility, the mock tool calls it may perform, and the safety boundary that prevents autonomous flight-control actions during the MVP.
"""

from __future__ import annotations

from typing import Any

from app.agents.base_agent import BaseAgent
from app.mcp.gateway import mcp_gateway


class IncidentResponseAgent(BaseAgent):
    name = "incident_response_agent"

    async def run(self, context: dict[str, Any]) -> dict[str, Any]:
        procedure = await mcp_gateway.call_tool(self.name, "safety.get_emergency_procedure", {"event_type": context.get("event_type", "low_battery")})
        approval = await mcp_gateway.call_tool(
            self.name,
            "drone.execute_guarded_command",
            {"action_summary": procedure.data["procedure"], "risk_level": context.get("risk_level", "high")},
        )
        return {**procedure.data, "approval_id": approval.approval_id, "tool_status": approval.status}
