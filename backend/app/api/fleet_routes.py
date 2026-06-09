"""Fleet and dispatch API routes.

English interview note:
- Fleet APIs support dashboard cards for drone/dock availability and draft
  dispatch planning.
- Dispatch planning is not vehicle execution. It returns an assignment artifact
  that can be reviewed by the operator.

中文说明：
- 这里服务机队状态页面和调度草案页面。
- 调度计划只是 artifact，不代表无人机已经执行。
"""

from fastapi import APIRouter

from app.agents.fleet_dispatch_agent import FleetDispatchAgent
from app.repositories.in_memory import fleet_repo

router = APIRouter(prefix="/api/fleet", tags=["fleet"])


@router.get("/status")
def status() -> dict:
    """Return mock fleet and dock availability."""

    return fleet_repo.status()


@router.post("/dispatch-plan")
async def dispatch_plan(payload: dict) -> dict:
    """Create a draft dispatch plan through ``FleetDispatchAgent``."""

    return await FleetDispatchAgent().run(payload)
