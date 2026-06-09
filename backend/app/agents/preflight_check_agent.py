"""Preflight-check specialist agent.

English interview note:
- This agent verifies readiness before a mission: vehicle state, payload state,
  and safety checklist.
- Even when checks pass, the MVP marks the result as requiring approval before
  a mission can be promoted toward execution.

中文说明：
- 该 Agent 负责飞前检查：机体状态、载荷状态、安全清单。
- 即使检查通过，MVP 也会标记需要人工审批，避免 AI 自动执行任务。
"""

from __future__ import annotations

from typing import Any

from app.agents.base_agent import BaseAgent
from app.mcp.gateway import mcp_gateway


class PreflightCheckAgent(BaseAgent):
    """Run mock preflight checks and return readiness status."""

    name = "preflight_check_agent"

    async def run(self, context: dict[str, Any]) -> dict[str, Any]:
        """Check vehicle, payload, and safety readiness through MCP."""

        drone_id = context.get("drone_id", "uav_001")
        vehicle = await mcp_gateway.call_tool(self.name, "drone.get_vehicle_state", {"drone_id": drone_id})
        payload = await mcp_gateway.call_tool(self.name, "drone.get_payload_status", {"drone_id": drone_id})
        result = await mcp_gateway.call_tool(self.name, "safety.run_preflight_check", context)
        tool_trace = [
            item.data["_tool_trace"]
            for item in (vehicle, payload, result)
            if isinstance(item.data.get("_tool_trace"), dict)
        ]
        return {**result.data, "approval_required": True, "_tool_trace": tool_trace}
