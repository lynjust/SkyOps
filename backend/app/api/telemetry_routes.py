"""
SkyOps detailed comment: Exposes a FastAPI route module. Each endpoint is intentionally thin: it validates HTTP input, delegates business logic to agents or services, and returns structured data for the dashboard.
"""

from fastapi import APIRouter

from app.agents.flight_monitor_copilot import FlightMonitorCopilot

router = APIRouter(prefix="/api/flights", tags=["telemetry"])


@router.post("/{flight_id}/monitor-event")
async def monitor_event(flight_id: str, payload: dict) -> dict:
    return await FlightMonitorCopilot().run({**payload, "flight_id": flight_id})
