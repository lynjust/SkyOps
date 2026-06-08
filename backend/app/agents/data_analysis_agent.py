"""
SkyOps detailed comment: Defines a SkyOps agent module. The comments in this file explain the agent responsibility, the mock tool calls it may perform, and the safety boundary that prevents autonomous flight-control actions during the MVP.
"""

from __future__ import annotations

from typing import Any

from app.agents.base_agent import BaseAgent
from app.mcp.gateway import mcp_gateway


class DataAnalysisAgent(BaseAgent):
    name = "data_analysis_agent"

    async def run(self, context: dict[str, Any]) -> dict[str, Any]:
        result = await mcp_gateway.call_tool(self.name, "media.run_defect_detection", context)
        return result.data
