"""
SkyOps detailed comment: Exposes a FastAPI route module. Each endpoint is intentionally thin: it validates HTTP input, delegates business logic to agents or services, and returns structured data for the dashboard.
"""

from fastapi import APIRouter

from app.agents.fleet_dispatch_agent import FleetDispatchAgent
from app.repositories.in_memory import fleet_repo

router = APIRouter(prefix="/api/fleet", tags=["fleet"])


@router.get("/status")
def status() -> dict:
    return fleet_repo.status()


@router.post("/dispatch-plan")
async def dispatch_plan(payload: dict) -> dict:
    return await FleetDispatchAgent().run(payload)
