"""Mission-planning specialist agent.

English interview note:
- This agent converts an operator request into a draft mission task, survey
  grid, camera/gimbal actions, geofence, rally points, validation, and QGC
  ``.plan`` JSON.
- It is "plan-first": produce reviewable artifacts before any upload or
  execution. The MVP never uploads the QGC plan to a real aircraft.
- Every drone-facing operation goes through mock MCP tools, keeping a clean
  adapter boundary for future MAVLink/QGC integration.

中文说明：
- 该 Agent 负责把自然语言任务转成任务草案、航线网格、相机/云台动作、地理围栏、
  rally point、校验结果和 QGC plan 草案。
- 当前是 plan-first 设计：先生成可复核草案，不上传、不执行。
- 所有无人机相关能力都通过 Mock MCP，未来可替换成真实适配器。
"""

from __future__ import annotations

import re
from typing import Any

from app.agents.base_agent import BaseAgent
from app.domain.models import MissionPlan, MissionTask
from app.evaluators import evaluate_mission_plan
from app.mcp.gateway import mcp_gateway
from app.repositories.in_memory import mission_repo


class MissionPlanningAgent(BaseAgent):
    """Create route drafts only; never upload routes to a real drone."""

    name = "mission_planning_agent"

    async def run(self, context: dict[str, Any]) -> dict[str, Any]:
        """Build a reviewable mission-plan artifact from operator context."""

        message = context.get("message", "")

        # Accept either Chinese "80米" or English "80m" style altitude mentions.
        altitude_match = re.search(r"(\d+(?:\.\d+)?)\s*(?:m|meter|meters|米)", message, re.IGNORECASE)
        altitude_m = float(altitude_match.group(1)) if altitude_match else 80.0

        # The task is persisted as a draft so downstream panels can display it.
        task = MissionTask(
            task_id="task_001",
            task_type="solar_inspection",
            site_id=context.get("site_id", "solar_site_A"),
            title="Area A solar-panel inspection",
            created_by=context.get("user_id", "operator_001"),
            required_payloads=["rgb", "thermal"],
            expected_outputs=["defect_findings", "inspection_report"],
        )
        mission_repo.create_task(task)

        # Plan-first mission tools are mock MCP calls today. They expose the
        # same discovery and policy boundary that a future MAVLink adapter will
        # use, while keeping this stage draft-only and QGC-reviewable.
        spec = await mcp_gateway.call_tool(
            self.name,
            "mission.build_mission_spec",
            {
                "mission_id": task.task_id,
                "site_id": task.site_id,
                "mission_type": task.task_type,
                "altitude_m": altitude_m,
                "speed_m_s": context.get("speed_m_s", 5.0),
                "overlap": context.get("overlap", 0.75),
                "payloads": task.required_payloads,
                "camera_action": context.get("camera_action", "take_photo_interval"),
            },
        )
        route = await mcp_gateway.call_tool(self.name, "mission.generate_survey_grid", {"mission_spec": spec.data})
        camera = await mcp_gateway.call_tool(self.name, "mission.insert_camera_actions", {"mission_spec": spec.data, "waypoints": route.data["waypoints"]})
        gimbal = await mcp_gateway.call_tool(self.name, "mission.insert_gimbal_actions", {"mission_spec": spec.data, "waypoints": route.data["waypoints"]})
        geofence = await mcp_gateway.call_tool(self.name, "safety.generate_geofence", {"mission_spec": spec.data})
        rally = await mcp_gateway.call_tool(self.name, "safety.generate_rally_points", {"mission_spec": spec.data})
        validation = await mcp_gateway.call_tool(
            self.name,
            "mission.validate_mission_items",
            {"mission_spec": spec.data, "waypoints": route.data["waypoints"], "battery_available_percent": context.get("battery_available_percent", 75)},
        )
        qgc_plan = await mcp_gateway.call_tool(
            self.name,
            "qgc.plan.export_plan_file",
            {
                "mission_spec": spec.data,
                "waypoints": route.data["waypoints"],
                "geofence": geofence.data["geofence"],
                "rally_points": rally.data["rally_points"],
            },
        )
        risk = await mcp_gateway.call_tool(
            self.name,
            "safety.evaluate_route_risk",
            {"estimated_battery_usage_percent": validation.data["battery_required_percent"]},
        )
        tool_results = [spec, route, camera, gimbal, geofence, rally, validation, qgc_plan, risk]
        tool_trace = [item.data["_tool_trace"] for item in tool_results if isinstance(item.data.get("_tool_trace"), dict)]
        plan = MissionPlan(
            mission_plan_id="plan_001",
            task_id=task.task_id,
            route_type=route.data["route_type"],
            waypoints=route.data["waypoints"],
            altitude_m=spec.data["altitude_m"],
            estimated_duration_min=route.data["estimated_duration_min"],
            estimated_battery_usage_percent=route.data["estimated_battery_usage_percent"],
            risk_level=risk.data["risk_level"],
        )
        mission_repo.save_plan(plan)
        result = {
            "mission_plan_id": plan.mission_plan_id,
            "task_id": task.task_id,
            "route_type": plan.route_type,
            "altitude_m": plan.altitude_m,
            "waypoint_count": len(plan.waypoints),
            "estimated_duration_min": plan.estimated_duration_min,
            "estimated_battery_usage_percent": plan.estimated_battery_usage_percent,
            "risk_level": plan.risk_level,
            "approval_required": True,
            "mission_spec": spec.data,
            "validation": validation.data,
            "qgc_plan": qgc_plan.data["plan_json"],
            "qgc_plan_review_required": qgc_plan.data["review_required"],
            "camera_actions": camera.data["camera_actions"],
            "gimbal_actions": gimbal.data["gimbal_actions"],
            "geofence": geofence.data["geofence"],
            "rally_points": rally.data["rally_points"],
            "_tool_trace": tool_trace,
        }
        result["evaluation"] = evaluate_mission_plan(result)
        if result["evaluation"]["status"] == "failed":
            result["blocked"] = True
            result["block_reason"] = "Mission plan failed evaluator gate."
        return result
