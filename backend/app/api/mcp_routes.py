"""
SkyOps detailed comment: Exposes a FastAPI route module. Each endpoint is intentionally thin: it validates HTTP input, delegates business logic to agents or services, and returns structured data for the dashboard.
"""

from typing import Any

from fastapi import APIRouter
from pydantic import BaseModel

from app.llm_tools.agent_tool_manifest import get_agent_tool_manifest, list_agent_tool_manifests
from app.llm_tools.tool_registry import list_canonical_tools
from app.mcp.gateway import mcp_gateway
from app.orchestration.agent_protocol import get_agent_card, list_agent_cards

router = APIRouter(prefix="/api/mcp", tags=["mcp"])


class ToolCallRequest(BaseModel):
    agent_name: str = "operator"
    tool_name: str
    arguments: dict[str, Any] = {}


@router.get("/tools")
def list_tools() -> list[dict[str, str]]:
    return mcp_gateway.list_tools()


@router.get("/agent-tool-manifests")
def agent_tool_manifests() -> dict[str, dict[str, Any]]:
    return list_agent_tool_manifests()


@router.get("/agent-tool-manifests/{agent_name}")
def agent_tool_manifest(agent_name: str) -> dict[str, Any]:
    return get_agent_tool_manifest(agent_name)


@router.get("/agent-cards")
def agent_cards() -> dict[str, dict[str, Any]]:
    return list_agent_cards()


@router.get("/agent-cards/{agent_name}")
def agent_card(agent_name: str) -> dict[str, Any]:
    return get_agent_card(agent_name).model_dump()


@router.get("/canonical-tools")
def canonical_tools() -> list[dict[str, Any]]:
    return list_canonical_tools()


@router.post("/tools/call")
async def call_tool(request: ToolCallRequest):
    return await mcp_gateway.call_tool(request.agent_name, request.tool_name, request.arguments)
