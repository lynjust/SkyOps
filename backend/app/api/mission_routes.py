"""Mission planning and QGC plan API routes.

English interview note:
- Mission APIs create draft mission artifacts and downloadable QGC ``.plan``
  JSON for manual review.
- The endpoint names may say "create", but in this MVP they create drafts only.
  They do not upload a mission to QGroundControl or a real aircraft.
- This file demonstrates the plan-first safety posture: build, validate, export
  for review, then require human approval before any future execution adapter.

中文说明：
- 这里负责任务草案、飞前检查和 QGC plan 草案导出。
- MVP 不连接真实无人机，也不上传任务；所有结果都用于人工复核。
- 体现 plan-first：先生成/校验/导出草案，再进入人工审批。
"""

import json
from typing import Any

from fastapi import APIRouter
from fastapi.responses import Response

from app.agents.mission_planning_agent import MissionPlanningAgent
from app.agents.preflight_check_agent import PreflightCheckAgent
from app.services.mission_spec import build_mission_spec, export_qgc_plan, generate_geofence, generate_rally_points, generate_survey_grid
from app.repositories.in_memory import mission_repo

router = APIRouter(prefix="/api/missions", tags=["missions"])


@router.post("")
async def create_mission(payload: dict):
    """Create a draft mission plan through ``MissionPlanningAgent``."""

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
    """List draft mission tasks stored by the in-memory repository."""

    return [task.model_dump() for task in mission_repo.list_tasks()]


@router.get("/{mission_id}")
def get_mission(mission_id: str) -> dict:
    """Return one draft mission task, preserving the existing 200/not-found shape."""

    task = mission_repo.get_task(mission_id)
    return task.model_dump() if task else {"detail": "not found"}


@router.post("/{mission_id}/preflight-check")
async def preflight(mission_id: str):
    """Run preflight checks for a draft mission id."""

    return await PreflightCheckAgent().run({"mission_id": mission_id})
