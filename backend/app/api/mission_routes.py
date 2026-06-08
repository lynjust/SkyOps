"""
SkyOps detailed comment: Exposes a FastAPI route module. Each endpoint is intentionally thin: it validates HTTP input, delegates business logic to agents or services, and returns structured data for the dashboard.
"""

import json
from typing import Any

from fastapi import APIRouter
from fastapi.responses import Response

from app.agents.mission_planning_agent import MissionPlanningAgent
from app.agents.preflight_check_agent import PreflightCheckAgent
from app.services.mission_spec import export_qgc_plan, generate_geofence, generate_rally_points, generate_survey_grid, build_mission_spec
from app.repositories.in_memory import mission_repo

router = APIRouter(prefix="/api/missions", tags=["missions"])


@router.post("")
async def create_mission(payload: dict):
    return await MissionPlanningAgent().run(payload)


@router.post("/qgc-plan/export")
async def export_qgc_plan_file(payload: dict[str, Any]) -> Response:
    """Generate a QGC .plan attachment for manual review only.

    This endpoint is stage-1 Plan-first behavior. It does not upload, start, or
    execute a mission on a vehicle.
    """

    spec = payload.get("mission_spec") if isinstance(payload.get("mission_spec"), dict) else build_mission_spec(payload)
    waypoints = payload.get("waypoints")
    if not isinstance(waypoints, list) or not waypoints:
        waypoints = generate_survey_grid({"mission_spec": spec})["waypoints"]
    geofence = payload.get("geofence")
    if not isinstance(geofence, dict):
        geofence = generate_geofence({"mission_spec": spec})["geofence"]
    rally_points = payload.get("rally_points")
    if not isinstance(rally_points, list):
        rally_points = generate_rally_points({"mission_spec": spec})["rally_points"]

    exported = export_qgc_plan({"mission_spec": spec, "waypoints": waypoints, "geofence": geofence, "rally_points": rally_points})
    filename = f"{str(spec.get('site_id', 'skyops')).replace(' ', '_')}_{str(spec.get('mission_id', 'draft')).replace(' ', '_')}.plan"
    return Response(
        content=json.dumps(exported["plan_json"], ensure_ascii=False, indent=2),
        media_type="application/json",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "X-SkyOps-Plan-Stage": "plan-first-manual-review",
        },
    )


@router.get("")
def list_missions() -> list[dict]:
    return [task.model_dump() for task in mission_repo.list_tasks()]


@router.get("/{mission_id}")
def get_mission(mission_id: str) -> dict:
    task = mission_repo.get_task(mission_id)
    return task.model_dump() if task else {"detail": "not found"}


@router.post("/{mission_id}/preflight-check")
async def preflight(mission_id: str):
    return await PreflightCheckAgent().run({"mission_id": mission_id})
