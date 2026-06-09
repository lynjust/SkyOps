"""Report-generation specialist agent.

English interview note:
- This agent turns inspection findings and flight context into a draft report.
- The report is an operator-facing artifact. It passes through
  ``evaluate_report_draft`` before being shown as valid.
- Report generation is L2 draft work, so it does not touch drone control.

中文说明：
- 该 Agent 负责把巡检结果和飞行上下文整理成报告草稿。
- 报告会经过 evaluator 做完整性校验。
- 报告生成属于草稿能力，不涉及无人机控制。
"""

from __future__ import annotations

from typing import Any

from app.agents.base_agent import BaseAgent
from app.evaluators import evaluate_report_draft
from app.mcp.gateway import mcp_gateway


class ReportAgent(BaseAgent):
    """Generate and validate a mock inspection report draft."""

    name = "report_agent"

    async def run(self, context: dict[str, Any]) -> dict[str, Any]:
        """Return a report draft with tool trace and evaluator result."""

        result = await mcp_gateway.call_tool(self.name, "report.generate_report_draft", context)
        data = dict(result.data)
        if isinstance(result.data.get("_tool_trace"), dict):
            data["_tool_trace"] = [result.data["_tool_trace"]]
        data["evaluation"] = evaluate_report_draft(data)
        if data["evaluation"]["status"] == "failed":
            data["blocked"] = True
            data["block_reason"] = "Report draft failed evaluator gate."
        return data
