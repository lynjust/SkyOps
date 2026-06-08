"""
SkyOps detailed comment: Exposes a FastAPI route module. Each endpoint is intentionally thin: it validates HTTP input, delegates business logic to agents or services, and returns structured data for the dashboard.
"""

import json

from fastapi import APIRouter
from fastapi.responses import StreamingResponse

from app.agents.orchestrator import orchestrator
from app.domain.models import AgentChatRequest, AgentChatResponse
from app.services.trace_export import export_trace_payload

router = APIRouter(prefix="/api/agent", tags=["agent"])


@router.post("/chat", response_model=AgentChatResponse)
async def chat(request: AgentChatRequest) -> AgentChatResponse:
    return await orchestrator.handle_chat(request)


@router.post("/trace/export")
async def trace_export(request: AgentChatRequest) -> dict:
    """Run one request and return a sanitized trace for debugging."""

    response = await orchestrator.handle_chat(request)
    return {
        "conversation_id": response.conversation_id,
        "message": response.message,
        "trace": export_trace_payload(response.structured_result),
    }


@router.post("/chat/stream")
async def chat_stream(request: AgentChatRequest) -> StreamingResponse:
    async def event_stream():
        async for event in orchestrator.stream_chat(request):
            yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n".encode("utf-8")

    return StreamingResponse(event_stream(), media_type="text/event-stream; charset=utf-8")
