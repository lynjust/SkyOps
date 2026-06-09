"""Flight-monitor copilot for telemetry risk analysis.

English interview note:
- This agent reads current telemetry-like context and returns a safety risk
  assessment, such as low battery or high wind.
- It can recommend actions like return-to-home, but recommendation is not
  execution. Safety-critical execution must create an approval request later.

中文说明：
- 该 Agent 负责飞行过程中的遥测风险判断。
- 它可以建议返航/降落等动作，但建议不等于执行；安全关键动作必须走审批。
"""

from __future__ import annotations

from typing import Any

from app.agents.base_agent import BaseAgent
from app.mcp.gateway import mcp_gateway


class FlightMonitorCopilot(BaseAgent):
    """Evaluate flight risk from telemetry context via a mock safety tool."""

    name = "flight_monitor_copilot"

    async def run(self, context: dict[str, Any]) -> dict[str, Any]:
        """Return risk level and recommended action for the monitor panel."""

        telemetry = await mcp_gateway.call_tool(
            self.name,
            "drone.get_realtime_telemetry",
            {"drone_id": context.get("drone_id", "uav_001")},
        )
        risk = await mcp_gateway.call_tool(self.name, "safety.detect_flight_risk", {**telemetry.data, **context})
        tool_trace = [
            item.data["_tool_trace"]
            for item in (telemetry, risk)
            if isinstance(item.data.get("_tool_trace"), dict)
        ]
        return {
            **risk.data,
            "telemetry": {key: value for key, value in telemetry.data.items() if key != "_tool_trace"},
            "_tool_trace": tool_trace,
        }
