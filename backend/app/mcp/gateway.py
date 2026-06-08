"""
SkyOps detailed comment: Implements the Mock MCP gateway.

English learning note: a "gateway" is the single choke point for tool calls. All
agents must pass through this class before a tool can run. That makes permission
checks, approval creation, and audit logging consistent across the whole system.

中文说明：所有 MCP tool 调用都必须经过这里，不能让 Agent 绕过审批和审计。
"""

from __future__ import annotations

from typing import Any

from app.domain.models import PermissionLevel, ToolCallResult
from app.llm_tools.agent_tool_manifest import can_agent_use_mcp_tool
from app.llm_tools.mcp_tools.catalog import MCP_TOOL_CATALOG
from app.mcp.mock_servers import execute_mock_tool
from app.mcp.tool_policy import ToolPolicy
from app.repositories.in_memory import approval_repo, audit_repo


class MCPGateway:
    """Policy-protected execution gateway for all mock MCP tool calls."""

    def __init__(self) -> None:
        self.policy = ToolPolicy()

    def list_tools(self) -> list[dict[str, str]]:
        """Expose tool names and permission levels for API clients and dashboards."""

        return MCP_TOOL_CATALOG

    def _attach_trace(
        self,
        result: ToolCallResult,
        *,
        agent_name: str,
        arguments: dict[str, Any],
        permission_level: str,
        approval_id: str | None = None,
    ) -> ToolCallResult:
        log = audit_repo.record(agent_name, result.tool_name, arguments, permission_level, result.message or result.status, approval_id or result.approval_id)
        data = dict(result.data)
        data["_tool_trace"] = {
            "tool_call_id": log.tool_call_id,
            "agent_name": agent_name,
            "tool_name": result.tool_name,
            "permission_level": permission_level,
            "status": result.status,
            "approval_id": approval_id or result.approval_id,
        }
        return result.model_copy(update={"data": data})

    async def call_tool(self, agent_name: str, tool_name: str, arguments: dict[str, Any]) -> ToolCallResult:
        """Check policy, create approvals when needed, execute safe mock tools, and audit every call."""

        level = self.policy.permission_for(tool_name)

        if not can_agent_use_mcp_tool(agent_name, tool_name):
            result = ToolCallResult(tool_name=tool_name, status="blocked", message=f"Tool is not in the manifest for agent {agent_name}.")
            return self._attach_trace(result, agent_name=agent_name, arguments=arguments, permission_level=PermissionLevel.L5_FORBIDDEN.value)

        # L5 tools are never executed. This protects hard safety boundaries such
        # as arming, direct attitude control, geofence override, or failsafe disable.
        if level == PermissionLevel.L5_FORBIDDEN:
            result = ToolCallResult(tool_name=tool_name, status="blocked", message="Tool is forbidden by safety policy.")
            return self._attach_trace(result, agent_name=agent_name, arguments=arguments, permission_level=level.value)

        # L3/L4 tools create an approval request instead of executing immediately.
        # 中文说明：业务写入和安全关键动作必须人工审批。
        if self.policy.requires_approval(level):
            approval = approval_repo.request(
                requested_by_agent=agent_name,
                tool_name=tool_name,
                action_summary=arguments.get("action_summary", f"Request approval for {tool_name}"),
                risk_level=arguments.get("risk_level", "medium"),
            )
            result = ToolCallResult(tool_name=tool_name, status="approval_required", message="Human approval is required before execution.", approval_id=approval.approval_id)
            return self._attach_trace(result, agent_name=agent_name, arguments=arguments, permission_level=level.value, approval_id=approval.approval_id)

        # L0/L1/L2 tools are read, analysis, or draft operations. They can run in
        # the MVP, but the audit log still records exactly which agent called them.
        result = await execute_mock_tool(tool_name, arguments)
        return self._attach_trace(result, agent_name=agent_name, arguments=arguments, permission_level=level.value)


mcp_gateway = MCPGateway()
