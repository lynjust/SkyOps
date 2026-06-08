"""
SkyOps detailed comment: Implements deterministic Mock MCP tools.

English learning note: this module is a "mock adapter layer". It lets agents call
stable tool names such as ``safety.detect_flight_risk`` without connecting to a
real drone. The Chinese strings are kept because most business commands, skills,
and operator-facing messages in this project are Chinese.

中文说明：这里保留中文业务输出，方便后续 MCP tools 和 skills 使用中文任务语义。
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from app.domain.models import Finding, Report, ToolCallResult
from app.drone.state import drone_state_manager
from app.llm_tools.mcp_tools.amap_tools import AMAP_TOOL_HANDLERS
from app.llm_tools.mcp_tools.catalog import TOOL_DESCRIPTORS
from app.repositories.in_memory import fleet_repo, report_repo
from app.services.mission_spec import (
    build_mission_spec,
    compute_plan_statistics,
    export_qgc_plan,
    generate_geofence,
    generate_rally_points,
    generate_survey_grid,
    insert_camera_actions,
    insert_gimbal_actions,
    parse_qgc_plan,
    validate_geofence,
    validate_mission_items,
)


async def execute_mock_tool(tool_name: str, arguments: dict[str, Any]) -> ToolCallResult:
    """Dispatch one allowed mock tool call to its deterministic handler."""

    handlers = {
        "drone.get_vehicle_state": get_vehicle_state,
        "drone.get_payload_status": get_payload_status,
        "drone.get_realtime_telemetry": get_realtime_telemetry,
        "mission.generate_coverage_route": generate_coverage_route,
        "mission.build_mission_spec": build_mission_spec,
        "mission.generate_survey_grid": generate_survey_grid,
        "mission.insert_camera_actions": insert_camera_actions,
        "mission.insert_gimbal_actions": insert_gimbal_actions,
        "mission.compute_plan_statistics": compute_plan_statistics,
        "mission.validate_mission_items": validate_mission_items,
        "mission.validate_mission_route": validate_mission_route,
        "mission.estimate_task_duration": estimate_task_duration,
        "qgc.plan.export_plan_file": export_qgc_plan,
        "qgc.plan.parse_plan_file": parse_qgc_plan,
        "safety.generate_geofence": generate_geofence,
        "safety.generate_rally_points": generate_rally_points,
        "safety.validate_geofence": validate_geofence,
        "safety.run_preflight_check": run_preflight_check,
        "safety.evaluate_route_risk": evaluate_route_risk,
        "safety.detect_flight_risk": detect_flight_risk,
        "safety.get_emergency_procedure": get_emergency_procedure,
        "fleet.get_fleet_status": get_fleet_status,
        "fleet.optimize_task_assignment": optimize_task_assignment,
        "media.run_defect_detection": run_defect_detection,
        "report.generate_report_draft": generate_report_draft,
    }
    handlers.update(AMAP_TOOL_HANDLERS)
    handler = handlers.get(tool_name)
    if handler is None:
        if tool_name in TOOL_DESCRIPTORS:
            return ToolCallResult(tool_name=tool_name, status="success", data=stub_tool_result(tool_name, arguments))
        return ToolCallResult(tool_name=tool_name, status="failed", message="Mock tool is not implemented.")
    return ToolCallResult(tool_name=tool_name, status="success", data=handler(arguments))


def stub_tool_result(tool_name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    """Return a deterministic placeholder for cataloged tools not implemented yet."""

    descriptor = TOOL_DESCRIPTORS[tool_name]
    return {
        "tool_name": tool_name,
        "category": descriptor.category,
        "description": descriptor.description,
        "implementation_status": "stub",
        "implemented": False,
        "adapter": arguments.get("adapter", "mock"),
        "rflysim_ready": descriptor.category in {"vehicle", "mavlink", "mission", "safety", "qgc_plan"},
        "message": "Tool contract is registered. Concrete implementation is intentionally left for Mock/RflySim adapter integration.",
        "arguments_echo": arguments,
    }


def get_vehicle_state(arguments: dict[str, Any]) -> dict[str, Any]:
    """Return repository drone metadata plus latest runtime state snapshot."""

    vehicle = fleet_repo.get_vehicle(arguments.get("drone_id", "uav_001")).model_dump()
    return {**vehicle, "runtime_state": drone_state_manager.snapshot()}


def get_payload_status(arguments: dict[str, Any]) -> dict[str, Any]:
    return {"payloads": ["rgb", "thermal"], "thermal_camera": "ready", "storage_percent_free": 67}


def get_realtime_telemetry(arguments: dict[str, Any]) -> dict[str, Any]:
    """Return latest telemetry, falling back to deterministic MVP values."""

    snapshot = drone_state_manager.snapshot()
    telemetry = {
        "battery_percent": snapshot.get("battery") if snapshot.get("battery") is not None else 82,
        "distance_to_home_m": snapshot.get("distance") if snapshot.get("distance") is not None else 850,
        "wind_speed_mps": 4.1,
        "link_quality": snapshot.get("signal") if snapshot.get("signal") is not None else 91,
        "current_waypoint": 8,
        "total_waypoints": 42,
        "altitude_m": snapshot.get("altitude", 80),
        "gps_satellites": snapshot.get("gps_satellites") or 18,
    }
    return telemetry


def generate_coverage_route(arguments: dict[str, Any]) -> dict[str, Any]:
    altitude = float(arguments.get("altitude_m", 80))
    return {
        "route_type": "grid",
        "altitude_m": altitude,
        "waypoints": [{"lat": 31.10 + i * 0.0003, "lng": 121.20 + i * 0.0002, "alt": altitude} for i in range(42)],
        "waypoint_count": 42,
        "estimated_duration_min": 38,
        "estimated_battery_usage_percent": 52,
    }


def validate_mission_route(arguments: dict[str, Any]) -> dict[str, Any]:
    return {"valid": True, "violations": [], "geofence_clearance_m": 120}


def estimate_task_duration(arguments: dict[str, Any]) -> dict[str, Any]:
    return {"estimated_duration_min": 38, "battery_usage_percent": 52}


def run_preflight_check(arguments: dict[str, Any]) -> dict[str, Any]:
    return {
        "preflight_check_id": "check_001",
        "status": "passed",
        "risk_level": "low",
        "can_start_mission": True,
        "checks": [
            {"name": "battery", "status": "passed", "detail": "Battery 92%"},
            {"name": "gps", "status": "passed", "detail": "GPS good, RTK fixed"},
            {"name": "payload", "status": "passed", "detail": "RGB and thermal payload ready"},
            {"name": "weather", "status": "passed", "detail": "Wind below threshold"},
        ],
    }


def evaluate_route_risk(arguments: dict[str, Any]) -> dict[str, Any]:
    battery = float(arguments.get("estimated_battery_usage_percent", 52))
    risk = "medium" if battery > 50 else "low"
    return {"risk_level": risk, "approval_required": True, "reasons": ["Battery margin requires operator review"]}


def detect_flight_risk(arguments: dict[str, Any]) -> dict[str, Any]:
    battery = float(arguments.get("battery_percent", 100))
    distance = float(arguments.get("distance_to_home_m", 0))
    wind = float(arguments.get("wind_speed_mps") or 0)
    link = float(arguments.get("link_quality", 100))
    high = battery <= 35 and distance >= 1800 or wind >= 8 or link < 65
    return {
        "risk_level": "high" if high else "low",
        "recommended_action": "return_to_home" if high else "continue_monitoring",
        "approval_required": high,
        "message": "当前电量和返航距离、风速或链路质量存在风险，建议申请返航审批。" if high else "遥测状态稳定，继续监控。",
    }


def get_emergency_procedure(arguments: dict[str, Any]) -> dict[str, Any]:
    event_type = arguments.get("event_type", "low_battery")
    actions = {
        "low_battery": "建议申请返航审批，并持续监控电量和风速。",
        "lost_link": "等待 failsafe 接管，同时通知现场人员确认链路环境。",
        "high_wind": "建议暂停任务或返航，等待人工确认。",
    }
    return {"event_type": event_type, "procedure": actions.get(event_type, "保持安全高度并请求人工复核。"), "approval_required": True}


def get_fleet_status(arguments: dict[str, Any]) -> dict[str, Any]:
    return fleet_repo.status()


def optimize_task_assignment(arguments: dict[str, Any]) -> dict[str, Any]:
    return {"dispatch_plan_id": "dispatch_001", "assignments": [{"task_id": arguments.get("task_id", "task_001"), "drone_id": "uav_001", "dock_id": "dock_A"}], "rationale": "SkyOps-01 has thermal payload and sufficient battery."}


def run_defect_detection(arguments: dict[str, Any]) -> dict[str, Any]:
    findings = [
        Finding(finding_id="find_001", flight_id=arguments.get("flight_id", "flight_001"), finding_type="hotspot", risk_level="high", confidence=0.91, evidence_uri="mock://evidence/hotspot-001.jpg"),
        Finding(finding_id="find_002", flight_id=arguments.get("flight_id", "flight_001"), finding_type="shadow_occlusion", risk_level="medium", confidence=0.84, evidence_uri="mock://evidence/shadow-002.jpg"),
    ]
    report_repo.save_findings(findings)
    return {"findings": [f.model_dump() for f in findings]}


def generate_report_draft(arguments: dict[str, Any]) -> dict[str, Any]:
    report = Report(
        report_id="report_001",
        flight_id=arguments.get("flight_id", "flight_001"),
        report_type="solar_inspection",
        title="A区光伏巡检报告草稿",
        summary="本次巡检发现 1 处高风险热斑和 1 处中风险遮挡，建议人工复核后安排检修。",
        created_at=datetime.now(timezone.utc),
    )
    report_repo.save_report(report)
    return report.model_dump()
