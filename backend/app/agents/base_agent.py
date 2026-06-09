"""Base class for SkyOps specialist agents.

English interview note:
- A specialist agent is a small business capability wrapper. It receives a
  context dict from ``AgentOrchestrator`` and returns a structured artifact for
  the dashboard, final NLG, and validation hooks.
- Agents do not talk to drones directly. Any drone-facing capability must go
  through the MCP gateway, which enforces permissions, approvals, and audit
  behavior.

中文说明：
- 专业 Agent 是业务能力封装：输入上下文，输出结构化 artifact。
- Agent 本身不直连无人机；所有无人机相关能力必须经过 MCP 网关，方便统一做权限、审批和审计。
"""

from __future__ import annotations

from typing import Any


class BaseAgent:
    """Common async interface implemented by every specialist agent.

    English: Keeping the interface tiny makes orchestration predictable.
    中文：接口保持很小，方便主编排器统一调用和测试。
    """

    name: str = "base_agent"

    async def run(self, context: dict[str, Any]) -> dict[str, Any]:
        """Run the agent and return a JSON-serializable artifact."""

        raise NotImplementedError
