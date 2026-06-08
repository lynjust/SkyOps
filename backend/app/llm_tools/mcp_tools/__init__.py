"""
SkyOps detailed comment: MCP tool metadata lives in this package.

English note: MCP tools represent backend capabilities. They are different from
LLM function-call tools: function tools classify user intent, while MCP tools are
capabilities that agents may request through the policy gateway.

中文说明：MCP tools 是系统能力清单，必须经过权限策略和审计。
"""

from app.llm_tools.mcp_tools.catalog import FORBIDDEN_TOOLS, MCP_TOOL_CATALOG, TOOL_PERMISSIONS

__all__ = ["FORBIDDEN_TOOLS", "MCP_TOOL_CATALOG", "TOOL_PERMISSIONS"]
