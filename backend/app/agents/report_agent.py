"""
SkyOps detailed comment: Defines a SkyOps agent module. The comments in this file explain the agent responsibility, the mock tool calls it may perform, and the safety boundary that prevents autonomous flight-control actions during the MVP.
"""

from __future__ import annotations

from typing import Any

from app.agents.base_agent import BaseAgent
from app.evaluators import evaluate_report_draft
from app.mcp.gateway import mcp_gateway


class ReportAgent(BaseAgent):
    name = "report_agent"

    async def run(self, context: dict[str, Any]) -> dict[str, Any]:
        result = await mcp_gateway.call_tool(self.name, "report.generate_report_draft", context)
        data = dict(result.data)
        if isinstance(result.data.get("_tool_trace"), dict):
            data["_tool_trace"] = [result.data["_tool_trace"]]
        data["evaluation"] = evaluate_report_draft(data)
        if data["evaluation"]["status"] == "failed":
            data["blocked"] = True
            data["block_reason"] = "Report draft failed evaluator gate."
        return data
