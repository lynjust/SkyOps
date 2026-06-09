"""MCP discovery and controlled tool-call API routes.

English interview note:
- MCP tools are the backend capability boundary. Agent-facing abilities are
  listed here for debugging, dashboard inspection, and contract tests.
- Tool calls still go through ``mcp_gateway``, which applies permission levels,
  approval requirements, blocked-tool handling, and audit behavior.
- This route is useful in interviews to explain separation between function
  tools for NLU and MCP tools for actual backend capabilities.

中文说明：
- MCP 是后端能力边界；这里暴露工具目录、Agent manifest、Agent Card 和 canonical tools。
- 即使通过 API 调用工具，也必须经过 MCP 网关的权限/审批/阻断/审计逻辑。
"""

from typing import Any

from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.llm_tools.agent_tool_manifest import get_agent_tool_manifest, list_agent_tool_manifests
from app.llm_tools.tool_registry import list_canonical_tools
from app.mcp.gateway import mcp_gateway
from app.orchestration.agent_protocol import get_agent_card, list_agent_cards

router = APIRouter(prefix="/api/mcp", tags=["mcp"])


class ToolCallRequest(BaseModel):
    """Request body for one MCP gateway call.

    English: ``default_factory`` avoids sharing one mutable dict between model
    instances.
    中文：使用 ``default_factory`` 避免多个请求模型共享同一个可变字典。
    """

    agent_name: str = "operator"
    tool_name: str
    arguments: dict[str, Any] = Field(default_factory=dict)


@router.get("/tools")
def list_tools() -> list[dict[str, str]]:
    """List raw MCP gateway tools."""

    return mcp_gateway.list_tools()


@router.get("/agent-tool-manifests")
def agent_tool_manifests() -> dict[str, dict[str, Any]]:
    """Return every agent's allowed tool manifest."""

    return list_agent_tool_manifests()


@router.get("/agent-tool-manifests/{agent_name}")
def agent_tool_manifest(agent_name: str) -> dict[str, Any]:
    """Return the tool manifest for one agent name."""

    return get_agent_tool_manifest(agent_name)


@router.get("/agent-cards")
def agent_cards() -> dict[str, dict[str, Any]]:
    """Return orchestration Agent Cards for all specialists."""

    return list_agent_cards()


@router.get("/agent-cards/{agent_name}")
def agent_card(agent_name: str) -> dict[str, Any]:
    """Return one Agent Card as JSON."""

    return get_agent_card(agent_name).model_dump()


@router.get("/canonical-tools")
def canonical_tools() -> list[dict[str, Any]]:
    """Return canonical tool semantics used across NLU, routing, and MCP."""

    return list_canonical_tools()


@router.post("/tools/call")
async def call_tool(request: ToolCallRequest):
    """Call a tool through MCP policy enforcement."""

    return await mcp_gateway.call_tool(request.agent_name, request.tool_name, request.arguments)
