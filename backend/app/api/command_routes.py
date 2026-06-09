""" 
SkyOps detailed comment: Exposes command-ingress API endpoints.

English interview note:
- `/api/commands/ingest` simulates an external UDP/HTTP command entering SkyOps.
- `/api/commands/recent` lets the dashboard show incoming commands and each microservice-style response.
- `/api/commands/dispatchable-tools` exposes the ActionRouter catalog borrowed from the reference implementation.
- This is an ingress simulation layer. It does not bypass the normal rejection,
  intent, approval, and audit paths.

中文说明：这里把外部指令入口、最近指令列表、可调度工具目录提供给 Dashboard。
"""

from fastapi import APIRouter
from pydantic import BaseModel

from app.action_router.dispatch_catalog import get_tool_catalog, get_tool_catalog_meta
from app.services.command_service import command_service

router = APIRouter(prefix="/api/commands", tags=["commands"])


class CommandRequest(BaseModel):
    """HTTP body for one simulated external command.

    English: ``source`` helps distinguish HTTP test input from UDP input.
    中文：``source`` 用于区分 HTTP 测试输入和 UDP 输入来源。
    """

    payload: str
    source: str = "http"


@router.post("/ingest")
def ingest_command(request: CommandRequest) -> dict:
    """Process one command through NLU/rejection/intent/chat/dashboard responders."""

    return command_service.handle_udp_payload(request.payload, request.source).model_dump()


@router.get("/recent")
def recent_commands() -> list[dict]:
    """Return recent incoming commands for the dashboard panel."""

    return [item.model_dump() for item in command_service.list_commands()]


@router.get("/dispatchable-tools")
def dispatchable_tools() -> dict:
    """Return function tools plus profile aliases that ActionRouter can dispatch."""

    return {"meta": get_tool_catalog_meta(), "tools": get_tool_catalog()}
