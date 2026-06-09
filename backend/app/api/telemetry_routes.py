"""Flight telemetry and monitoring API routes.

English interview note:
- This endpoint lets the frontend or scenario replay submit telemetry-like
  events into ``FlightMonitorCopilot``.
- The response is a risk assessment and recommendation, not real flight control.

中文说明：
- 该接口用于提交飞行过程事件/遥测上下文给飞行监控 Copilot。
- 返回风险判断和建议，不直接控制无人机。
"""

from fastapi import APIRouter

from app.agents.flight_monitor_copilot import FlightMonitorCopilot

router = APIRouter(prefix="/api/flights", tags=["telemetry"])


@router.post("/{flight_id}/monitor-event")
async def monitor_event(flight_id: str, payload: dict) -> dict:
    """Analyze one telemetry event for a flight."""

    return await FlightMonitorCopilot().run({**payload, "flight_id": flight_id})
