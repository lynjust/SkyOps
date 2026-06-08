"""
SkyOps detailed comment: Policy evaluator for MCP tool permissions.

English note: this module imports tool metadata from ``app.llm_tools.mcp_tools`` and only
answers policy questions. It deliberately does not execute tools, create approval
records, or write audit logs.

中文说明：权限判断和工具执行分离，便于学习和维护。
"""

from __future__ import annotations

from app.domain.models import PermissionLevel
from app.llm_tools.mcp_tools.catalog import FORBIDDEN_TOOLS, TOOL_PERMISSIONS


class ToolPolicy:
    """Small policy object used by the MCP gateway before every tool call."""

    def permission_for(self, tool_name: str) -> PermissionLevel:
        if tool_name in FORBIDDEN_TOOLS:
            return PermissionLevel.L5_FORBIDDEN
        return TOOL_PERMISSIONS.get(tool_name, PermissionLevel.L5_FORBIDDEN)

    def requires_approval(self, level: PermissionLevel) -> bool:
        return level in {PermissionLevel.L3_BUSINESS_WRITE, PermissionLevel.L4_SAFETY_CRITICAL}

    def is_allowed_without_approval(self, level: PermissionLevel) -> bool:
        return level in {PermissionLevel.L0_READ, PermissionLevel.L1_ANALYSIS, PermissionLevel.L2_DRAFT}
