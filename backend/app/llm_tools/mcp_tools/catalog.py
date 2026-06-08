"""
SkyOps detailed comment: Central catalog for Mock MCP tools and permissions.

English note: keeping this catalog separate from the gateway makes the tool list
easier to inspect, document, and later replace with real MCP server descriptors.
The gateway still owns enforcement.

中文说明：这里仅定义工具和权限，不执行工具。
"""

from __future__ import annotations

from dataclasses import dataclass

from app.domain.models import PermissionLevel

FORBIDDEN_TOOLS = {
    "drone.arm_and_takeoff",
    "drone.direct_attitude_control",
    "safety.override_geofence",
    "safety.disable_failsafe",
    "safety.disable_return_home",
}

@dataclass(frozen=True)
class ToolDescriptor:
    name: str
    permission_level: PermissionLevel
    description: str
    category: str
    implementation_status: str = "stub"


TOOL_DESCRIPTORS: dict[str, ToolDescriptor] = {
    # Current drone, mission, safety, fleet, media, report, map, and audit tools.
    "drone.get_vehicle_state": ToolDescriptor("drone.get_vehicle_state", PermissionLevel.L0_READ, "Read vehicle metadata and runtime state snapshot.", "drone", "implemented"),
    "drone.get_payload_status": ToolDescriptor("drone.get_payload_status", PermissionLevel.L0_READ, "Read RGB/thermal payload readiness and storage status.", "drone", "implemented"),
    "drone.get_realtime_telemetry": ToolDescriptor("drone.get_realtime_telemetry", PermissionLevel.L0_READ, "Read current telemetry such as battery, altitude, link, GPS, and distance.", "drone", "implemented"),
    "drone.execute_guarded_command": ToolDescriptor("drone.execute_guarded_command", PermissionLevel.L4_SAFETY_CRITICAL, "Request approval for guarded drone command execution.", "drone"),
    "mission.generate_coverage_route": ToolDescriptor("mission.generate_coverage_route", PermissionLevel.L2_DRAFT, "Generate a mock grid/coverage route draft.", "mission", "implemented"),
    "mission.validate_mission_route": ToolDescriptor("mission.validate_mission_route", PermissionLevel.L1_ANALYSIS, "Validate route shape and geofence clearance.", "mission", "implemented"),
    "mission.estimate_task_duration": ToolDescriptor("mission.estimate_task_duration", PermissionLevel.L1_ANALYSIS, "Estimate mission duration and battery usage.", "mission", "implemented"),
    "mission.create_scheduled_mission": ToolDescriptor("mission.create_scheduled_mission", PermissionLevel.L3_BUSINESS_WRITE, "Create or schedule a mission after approval.", "mission"),
    "safety.run_preflight_check": ToolDescriptor("safety.run_preflight_check", PermissionLevel.L1_ANALYSIS, "Run preflight readiness checks.", "safety", "implemented"),
    "safety.evaluate_route_risk": ToolDescriptor("safety.evaluate_route_risk", PermissionLevel.L1_ANALYSIS, "Evaluate route risk and approval need.", "safety", "implemented"),
    "safety.detect_flight_risk": ToolDescriptor("safety.detect_flight_risk", PermissionLevel.L1_ANALYSIS, "Detect in-flight risk from telemetry.", "safety", "implemented"),
    "safety.get_emergency_procedure": ToolDescriptor("safety.get_emergency_procedure", PermissionLevel.L1_ANALYSIS, "Return recommended emergency handling procedure.", "safety", "implemented"),
    "fleet.get_fleet_status": ToolDescriptor("fleet.get_fleet_status", PermissionLevel.L0_READ, "Read fleet, dock, and vehicle availability.", "fleet", "implemented"),
    "fleet.optimize_task_assignment": ToolDescriptor("fleet.optimize_task_assignment", PermissionLevel.L2_DRAFT, "Draft drone/dock assignment for a task.", "fleet", "implemented"),
    "media.run_defect_detection": ToolDescriptor("media.run_defect_detection", PermissionLevel.L1_ANALYSIS, "Run mock inspection defect detection.", "media", "implemented"),
    "report.generate_report_draft": ToolDescriptor("report.generate_report_draft", PermissionLevel.L2_DRAFT, "Generate report draft from inspection findings.", "report", "implemented"),
    "report.export_report": ToolDescriptor("report.export_report", PermissionLevel.L3_BUSINESS_WRITE, "Export a report after approval.", "report"),
    "approval.request_approval": ToolDescriptor("approval.request_approval", PermissionLevel.L3_BUSINESS_WRITE, "Create human approval request.", "approval"),
    "maps.regeocode": ToolDescriptor("maps.regeocode", PermissionLevel.L0_READ, "Convert coordinates to address context.", "maps", "implemented"),
    "maps.geo": ToolDescriptor("maps.geo", PermissionLevel.L0_READ, "Convert address/place text to coordinates.", "maps", "implemented"),
    "maps.weather": ToolDescriptor("maps.weather", PermissionLevel.L0_READ, "Read weather for location context.", "maps", "implemented"),
    "safety.weather_flyability": ToolDescriptor("safety.weather_flyability", PermissionLevel.L1_ANALYSIS, "Analyze weather suitability for flight.", "safety", "implemented"),
    "safety.maps_check_no_fly_zone": ToolDescriptor("safety.maps_check_no_fly_zone", PermissionLevel.L1_ANALYSIS, "Mock no-fly-zone check.", "safety", "implemented"),
    "audit.record_tool_call": ToolDescriptor("audit.record_tool_call", PermissionLevel.L0_READ, "Record or expose audit event metadata.", "audit"),
    # QGC-inspired mission planning tools.
    "mission.build_mission_spec": ToolDescriptor("mission.build_mission_spec", PermissionLevel.L2_DRAFT, "Normalize operator intent into a structured MissionSpec draft.", "mission", "implemented"),
    "qgc.plan.parse_plan_file": ToolDescriptor("qgc.plan.parse_plan_file", PermissionLevel.L0_READ, "Parse QGroundControl .plan JSON into SkyOps mission objects.", "qgc_plan", "implemented"),
    "qgc.plan.export_plan_file": ToolDescriptor("qgc.plan.export_plan_file", PermissionLevel.L2_DRAFT, "Export SkyOps route draft as QGC-compatible .plan JSON.", "qgc_plan", "implemented"),
    "mission.compute_plan_statistics": ToolDescriptor("mission.compute_plan_statistics", PermissionLevel.L1_ANALYSIS, "Calculate waypoint count, route length, duration, and battery estimate.", "mission", "implemented"),
    "mission.generate_survey_grid": ToolDescriptor("mission.generate_survey_grid", PermissionLevel.L2_DRAFT, "Generate area/survey grid route for solar field or site inspection.", "mission", "implemented"),
    "mission.generate_corridor_scan": ToolDescriptor("mission.generate_corridor_scan", PermissionLevel.L2_DRAFT, "Generate corridor route for road, river, pipe, or perimeter inspection.", "mission"),
    "mission.insert_camera_actions": ToolDescriptor("mission.insert_camera_actions", PermissionLevel.L2_DRAFT, "Add photo/video or distance-trigger camera actions to route draft.", "mission", "implemented"),
    "mission.insert_gimbal_actions": ToolDescriptor("mission.insert_gimbal_actions", PermissionLevel.L2_DRAFT, "Add gimbal pitch/yaw actions to route draft.", "mission", "implemented"),
    "mission.normalize_waypoints": ToolDescriptor("mission.normalize_waypoints", PermissionLevel.L1_ANALYSIS, "Normalize altitude, speed, camera actions, and waypoint schema.", "mission"),
    "mission.validate_mission_items": ToolDescriptor("mission.validate_mission_items", PermissionLevel.L1_ANALYSIS, "Validate planned mission items before upload or simulation.", "mission", "implemented"),
    "mission.request_plan_upload": ToolDescriptor("mission.request_plan_upload", PermissionLevel.L4_SAFETY_CRITICAL, "Create approval request for future vehicle mission upload.", "mission"),
    # GeoFence and rally tools.
    "safety.validate_geofence": ToolDescriptor("safety.validate_geofence", PermissionLevel.L1_ANALYSIS, "Check route against polygon/circle geofence constraints.", "safety", "implemented"),
    "safety.generate_geofence": ToolDescriptor("safety.generate_geofence", PermissionLevel.L2_DRAFT, "Draft geofence from site boundary or operator input.", "safety", "implemented"),
    "safety.generate_rally_points": ToolDescriptor("safety.generate_rally_points", PermissionLevel.L2_DRAFT, "Recommend safe rally or alternate landing points.", "safety", "implemented"),
    "safety.validate_rally_points": ToolDescriptor("safety.validate_rally_points", PermissionLevel.L1_ANALYSIS, "Check rally points for distance, terrain, and boundary constraints.", "safety"),
    "safety.evaluate_return_path": ToolDescriptor("safety.evaluate_return_path", PermissionLevel.L1_ANALYSIS, "Estimate return-to-home or rally feasibility from current state.", "safety"),
    # Vehicle state tools for a QGC Fly View-like state model.
    "vehicle.get_heartbeat_status": ToolDescriptor("vehicle.get_heartbeat_status", PermissionLevel.L0_READ, "Read mock heartbeat, online/offline, system id, and component id.", "vehicle"),
    "vehicle.list_connected_vehicles": ToolDescriptor("vehicle.list_connected_vehicles", PermissionLevel.L0_READ, "List known or connected vehicles for multi-vehicle operations.", "vehicle"),
    "vehicle.get_active_vehicle": ToolDescriptor("vehicle.get_active_vehicle", PermissionLevel.L0_READ, "Return the currently selected vehicle context.", "vehicle"),
    "vehicle.get_flight_readiness": ToolDescriptor("vehicle.get_flight_readiness", PermissionLevel.L1_ANALYSIS, "Explain ready/not-ready state and blockers.", "vehicle"),
    "vehicle.get_telemetry_snapshot": ToolDescriptor("vehicle.get_telemetry_snapshot", PermissionLevel.L0_READ, "Return QGC Fly View-like telemetry and navigation state snapshot.", "vehicle"),
    "vehicle.get_mode_status": ToolDescriptor("vehicle.get_mode_status", PermissionLevel.L0_READ, "Read flight mode, armed state, and failsafe state.", "vehicle"),
    "vehicle.get_parameter_summary": ToolDescriptor("vehicle.get_parameter_summary", PermissionLevel.L0_READ, "Read selected parameter groups without changing them.", "vehicle"),
    "vehicle.detect_state_anomaly": ToolDescriptor("vehicle.detect_state_anomaly", PermissionLevel.L1_ANALYSIS, "Detect low battery, weak GPS, link degradation, and high wind.", "vehicle"),
    "vehicle.request_mode_change": ToolDescriptor("vehicle.request_mode_change", PermissionLevel.L4_SAFETY_CRITICAL, "Create approval request for future flight mode change.", "vehicle"),
    # MAVLink adapter tools. Decode, inspect, validate, or simulate only in the MVP.
    "mavlink.decode_message": ToolDescriptor("mavlink.decode_message", PermissionLevel.L0_READ, "Decode one MAVLink message into structured fields.", "mavlink"),
    "mavlink.inspect_stream": ToolDescriptor("mavlink.inspect_stream", PermissionLevel.L0_READ, "Summarize mock MAVLink stream like a MAVLink Inspector.", "mavlink"),
    "mavlink.get_message_rates": ToolDescriptor("mavlink.get_message_rates", PermissionLevel.L0_READ, "Read observed MAVLink message rates.", "mavlink"),
    "mavlink.request_message_interval": ToolDescriptor("mavlink.request_message_interval", PermissionLevel.L3_BUSINESS_WRITE, "Request message-rate change through approval or mock path.", "mavlink"),
    "mavlink.validate_mission_items": ToolDescriptor("mavlink.validate_mission_items", PermissionLevel.L1_ANALYSIS, "Validate mission items against MAVLink constraints.", "mavlink"),
    "mavlink.simulate_mission_upload": ToolDescriptor("mavlink.simulate_mission_upload", PermissionLevel.L2_DRAFT, "Simulate mission upload protocol without touching a real vehicle.", "mavlink"),
    "mavlink.simulate_mission_download": ToolDescriptor("mavlink.simulate_mission_download", PermissionLevel.L0_READ, "Simulate mission download protocol.", "mavlink"),
    "mavlink.get_adapter_capabilities": ToolDescriptor("mavlink.get_adapter_capabilities", PermissionLevel.L0_READ, "Report PX4, ArduPilot, Mock, or RflySim adapter capability flags.", "mavlink"),
    "mavlink.check_signing_status": ToolDescriptor("mavlink.check_signing_status", PermissionLevel.L1_ANALYSIS, "Check mock link signing and protocol security status.", "mavlink"),
    "mavlink.build_command_long": ToolDescriptor("mavlink.build_command_long", PermissionLevel.L2_DRAFT, "Build COMMAND_LONG payload for inspection only; do not execute.", "mavlink"),
    # Logs and diagnostics.
    "logs.list_vehicle_logs": ToolDescriptor("logs.list_vehicle_logs", PermissionLevel.L0_READ, "List mock vehicle logs.", "logs"),
    "logs.request_log_download": ToolDescriptor("logs.request_log_download", PermissionLevel.L3_BUSINESS_WRITE, "Request log download through approval or workflow path.", "logs"),
    "diagnostics.run_link_check": ToolDescriptor("diagnostics.run_link_check", PermissionLevel.L1_ANALYSIS, "Analyze link health and message loss.", "diagnostics"),
    "diagnostics.run_protocol_check": ToolDescriptor("diagnostics.run_protocol_check", PermissionLevel.L1_ANALYSIS, "Analyze protocol compatibility and adapter readiness.", "diagnostics"),
}

TOOL_PERMISSIONS: dict[str, PermissionLevel] = {
    name: descriptor.permission_level for name, descriptor in TOOL_DESCRIPTORS.items()
}

MCP_TOOL_CATALOG: list[dict[str, str]] = [
    {
        "name": descriptor.name,
        "permission_level": descriptor.permission_level.value,
        "description": descriptor.description,
        "category": descriptor.category,
        "implementation_status": descriptor.implementation_status,
    }
    for descriptor in TOOL_DESCRIPTORS.values()
]

LEGACY_TOOL_PERMISSIONS: dict[str, PermissionLevel] = {
    "drone.get_vehicle_state": PermissionLevel.L0_READ,
    "drone.get_payload_status": PermissionLevel.L0_READ,
    "drone.get_realtime_telemetry": PermissionLevel.L0_READ,
    "drone.execute_guarded_command": PermissionLevel.L4_SAFETY_CRITICAL,
    "mission.generate_coverage_route": PermissionLevel.L2_DRAFT,
    "mission.validate_mission_route": PermissionLevel.L1_ANALYSIS,
    "mission.estimate_task_duration": PermissionLevel.L1_ANALYSIS,
    "mission.create_scheduled_mission": PermissionLevel.L3_BUSINESS_WRITE,
    "safety.run_preflight_check": PermissionLevel.L1_ANALYSIS,
    "safety.evaluate_route_risk": PermissionLevel.L1_ANALYSIS,
    "safety.detect_flight_risk": PermissionLevel.L1_ANALYSIS,
    "safety.get_emergency_procedure": PermissionLevel.L1_ANALYSIS,
    "fleet.get_fleet_status": PermissionLevel.L0_READ,
    "fleet.optimize_task_assignment": PermissionLevel.L2_DRAFT,
    "media.run_defect_detection": PermissionLevel.L1_ANALYSIS,
    "report.generate_report_draft": PermissionLevel.L2_DRAFT,
    "report.export_report": PermissionLevel.L3_BUSINESS_WRITE,
    "approval.request_approval": PermissionLevel.L3_BUSINESS_WRITE,
    "maps.regeocode": PermissionLevel.L0_READ,
    "maps.geo": PermissionLevel.L0_READ,
    "maps.weather": PermissionLevel.L0_READ,
    "safety.weather_flyability": PermissionLevel.L1_ANALYSIS,
    "safety.maps_check_no_fly_zone": PermissionLevel.L1_ANALYSIS,
    "audit.record_tool_call": PermissionLevel.L0_READ,
}
