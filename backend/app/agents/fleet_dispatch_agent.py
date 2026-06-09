"""Fleet-dispatch specialist agent.

English interview note:
- This agent chooses a draft assignment for drones, docks, and tasks.
- It first reads mock fleet status, then asks the mock optimizer for an
  assignment plan.
- Dispatch planning is business planning, not real drone control. Any later
  execution would still require the configured approval path.

中文说明：
- 该 Agent 负责机队/机场/任务的调度草案。
- 先读取模拟机队状态，再生成模拟任务分配。
- 调度结果只是业务计划，不会直接控制无人机执行。
"""

from __future__ import annotations

from typing import Any

from app.agents.base_agent import BaseAgent
from app.mcp.gateway import mcp_gateway


class FleetDispatchAgent(BaseAgent):
    """Build a mock dispatch plan from fleet status and task context."""

    name = "fleet_dispatch_agent"

    async def run(self, context: dict[str, Any]) -> dict[str, Any]:
        """Return optimized assignment data from MCP mock tools."""

        fleet = await mcp_gateway.call_tool(self.name, "fleet.get_fleet_status", {})
        result = await mcp_gateway.call_tool(self.name, "fleet.optimize_task_assignment", context)
        tool_trace = [
            item.data["_tool_trace"]
            for item in (fleet, result)
            if isinstance(item.data.get("_tool_trace"), dict)
        ]
        return {**result.data, "_tool_trace": tool_trace}
