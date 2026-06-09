"""Data-analysis specialist agent for inspection media.

English interview note:
- This agent represents the post-flight or uploaded-media analysis stage.
- In the MVP it calls the mock MCP tool ``media.run_defect_detection`` and
  returns findings such as hot spots or occlusion defects.
- It is analysis-only; it never triggers flight-control behavior.

中文说明：
- 该 Agent 负责巡检媒体/图片分析阶段。
- MVP 中只调用 Mock MCP 的缺陷检测工具，返回热斑、遮挡等模拟结果。
- 它只做分析，不产生任何飞控动作。
"""

from __future__ import annotations

from typing import Any

from app.agents.base_agent import BaseAgent
from app.mcp.gateway import mcp_gateway


class DataAnalysisAgent(BaseAgent):
    """Run mock defect detection and expose findings as a dashboard artifact."""

    name = "data_analysis_agent"

    async def run(self, context: dict[str, Any]) -> dict[str, Any]:
        """Call the MCP analysis tool and return its structured payload.

        English: ``mcp_gateway`` is the boundary where tool permissions live.
        中文：权限控制在 MCP 网关里，不在 Agent 内部私自执行工具。
        """

        result = await mcp_gateway.call_tool(self.name, "media.run_defect_detection", context)
        return result.data
