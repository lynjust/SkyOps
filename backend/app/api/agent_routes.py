"""Agent chat and trace HTTP routes.

English interview note:
- These endpoints expose the main-agent workflow to the frontend copilot panel.
- ``/chat`` returns one complete structured response.
- ``/chat/stream`` streams progress events and final NLG tokens for a richer UI.
- ``/trace/export`` returns a sanitized trace; it is useful for demos and
  debugging without exposing hidden prompts, secrets, or chain-of-thought.

中文说明：
- 这里把主 Agent 编排能力暴露给前端右侧 Copilot。
- ``/chat`` 返回完整结果，``/chat/stream`` 返回 SSE 流式进度。
- ``/trace/export`` 用于导出脱敏链路，方便调试和面试演示。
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
    """Run the full orchestrator once and return dashboard-ready output."""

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
    """Stream orchestrator progress as Server-Sent Events."""

    async def event_stream():
        async for event in orchestrator.stream_chat(request):
            yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n".encode("utf-8")

    return StreamingResponse(event_stream(), media_type="text/event-stream; charset=utf-8")
