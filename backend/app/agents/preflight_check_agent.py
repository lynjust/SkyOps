"""
SkyOps detailed comment: Defines a SkyOps agent module. The comments in this file explain the agent responsibility, the mock tool calls it may perform, and the safety boundary that prevents autonomous flight-control actions during the MVP.
"""

from __future__ import annotations

from typing import Any

from app.agents.base_agent import BaseAgent
from app.mcp.gateway import mcp_gateway


class PreflightCheckAgent(BaseAgent):
    name = "preflight_check_agent"

    async def run(self, context: dict[str, Any]) -> dict[str, Any]:
        await mcp_gateway.call_tool(self.name, "drone.get_vehicle_state", {"drone_id": context.get("drone_id", "uav_001")})
        await mcp_gateway.call_tool(self.name, "drone.get_payload_status", {"drone_id": context.get("drone_id", "uav_001")})
        result = await mcp_gateway.call_tool(self.name, "safety.run_preflight_check", context)
        return {**result.data, "approval_required": True}
