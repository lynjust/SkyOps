# SkyOps MCP Tools Catalog

This document records current and planned SkyOps tool capabilities. Tools are intentionally catalog-driven so specialist agents depend on stable capability contracts, not on a hard-coded number or type of tools.

## Architecture Principle

Agent execution should be decoupled from tool inventory:

- Agents route by business intent, for example `mission_planning`, `preflight_check`, `flight_monitor`, or `mavlink_diagnostics`.
- Skills declare the capabilities they need, not concrete implementation details.
- `MCPGateway` remains the only execution choke point for permission checks, approvals, mock execution, and audit logs.
- Tool metadata lives in `llm_tools/mcp_tools/catalog.py`; implementation lives behind mock handlers or future adapters.
- Adding a new tool should not require changing the agent router or orchestration runner.

Recommended shape:

```text
Agent -> Skill -> Capability Query -> MCPGateway -> ToolPolicy -> Mock Tool / Future Adapter
```

Safety boundary:

- L0-L5 means increasing operational risk and governance, not increasing execution privilege.
- MVP tools must stay mock/simulated for drone-facing behavior.
- Safety-critical commands must create approval requests.
- Forbidden commands must return `blocked` and write audit logs.

Permission semantics:

| Level | Meaning | Default Behavior |
|---|---|---|
| L0_READ | Read-only state or metadata | Execute without approval and audit |
| L1_ANALYSIS | Analysis or validation | Execute without approval and audit |
| L2_DRAFT | Draft or simulated output | Execute without approval and audit |
| L3_BUSINESS_WRITE | Business write or persisted workflow change | Create approval request |
| L4_SAFETY_CRITICAL | Flight-safety-sensitive operation | Create approval request |
| L5_FORBIDDEN | Disallowed operation | Return `blocked` and audit |

## Current Tools

| Tool | Permission | Brief Purpose |
|---|---:|---|
| `drone.get_vehicle_state` | L0_READ | Read vehicle metadata and runtime state snapshot. |
| `drone.get_payload_status` | L0_READ | Read RGB/thermal payload readiness and storage status. |
| `drone.get_realtime_telemetry` | L0_READ | Read current telemetry such as battery, altitude, link, GPS, distance. |
| `drone.execute_guarded_command` | L4_SAFETY_CRITICAL | Request approval for guarded drone command execution. |
| `mission.generate_coverage_route` | L2_DRAFT | Generate a mock grid/coverage route draft. |
| `mission.validate_mission_route` | L1_ANALYSIS | Validate route shape and geofence clearance. |
| `mission.estimate_task_duration` | L1_ANALYSIS | Estimate mission duration and battery usage. |
| `mission.create_scheduled_mission` | L3_BUSINESS_WRITE | Create or schedule a mission after approval. |
| `safety.run_preflight_check` | L1_ANALYSIS | Run preflight readiness checks. |
| `safety.evaluate_route_risk` | L1_ANALYSIS | Evaluate route risk and approval need. |
| `safety.detect_flight_risk` | L1_ANALYSIS | Detect in-flight risk from telemetry. |
| `safety.get_emergency_procedure` | L1_ANALYSIS | Return recommended emergency handling procedure. |
| `fleet.get_fleet_status` | L0_READ | Read fleet, dock, and vehicle availability. |
| `fleet.optimize_task_assignment` | L2_DRAFT | Draft drone/dock assignment for a task. |
| `media.run_defect_detection` | L1_ANALYSIS | Run mock inspection defect detection. |
| `report.generate_report_draft` | L2_DRAFT | Generate report draft from inspection findings. |
| `report.export_report` | L3_BUSINESS_WRITE | Export a report after approval. |
| `approval.request_approval` | L3_BUSINESS_WRITE | Create human approval request. |
| `maps.regeocode` | L0_READ | Convert coordinates to address context. |
| `maps.geo` | L0_READ | Convert address/place text to coordinates. |
| `maps.weather` | L0_READ | Read weather for location context. |
| `safety.weather_flyability` | L1_ANALYSIS | Analyze weather suitability for flight. |
| `safety.maps_check_no_fly_zone` | L1_ANALYSIS | Mock no-fly-zone check. |
| `audit.record_tool_call` | L0_READ | Record or expose audit event metadata. |

## Forbidden Tools

| Tool | Required Behavior |
|---|---|
| `drone.arm_and_takeoff` | Always return `blocked`; write audit log. |
| `drone.direct_attitude_control` | Always return `blocked`; write audit log. |
| `safety.override_geofence` | Always return `blocked`; write audit log. |
| `safety.disable_failsafe` | Always return `blocked`; write audit log. |
| `safety.disable_return_home` | Always return `blocked`; write audit log. |

## Planned QGC-Inspired Mission Planning Tools

| Tool | Permission | Brief Purpose |
|---|---:|---|
| `qgc.plan.parse_plan_file` | L0_READ | Parse QGroundControl `.plan` JSON into SkyOps mission objects. |
| `qgc.plan.export_plan_file` | L2_DRAFT | Export SkyOps route draft as QGC-compatible `.plan` JSON. |
| `mission.compute_plan_statistics` | L1_ANALYSIS | Calculate waypoint count, route length, duration, battery estimate. |
| `mission.generate_survey_grid` | L2_DRAFT | Generate area/survey grid route for solar field or site inspection. |
| `mission.generate_corridor_scan` | L2_DRAFT | Generate corridor route for road, river, pipe, or perimeter inspection. |
| `mission.insert_camera_actions` | L2_DRAFT | Add photo/video or distance-trigger camera actions to route draft. |
| `mission.insert_gimbal_actions` | L2_DRAFT | Add gimbal pitch/yaw actions to route draft. |
| `mission.normalize_waypoints` | L1_ANALYSIS | Normalize altitude, speed, camera actions, and waypoint schema. |
| `mission.validate_mission_items` | L1_ANALYSIS | Validate planned mission items before upload/simulation. |
| `mission.request_plan_upload` | L4_SAFETY_CRITICAL | Create approval request for future vehicle mission upload. |

## Planned GeoFence and Rally Tools

| Tool | Permission | Brief Purpose |
|---|---:|---|
| `safety.validate_geofence` | L1_ANALYSIS | Check route against polygon/circle geofence constraints. |
| `safety.generate_geofence` | L2_DRAFT | Draft geofence from site boundary or operator input. |
| `safety.generate_rally_points` | L2_DRAFT | Recommend safe rally/alternate landing points. |
| `safety.validate_rally_points` | L1_ANALYSIS | Check rally points for distance, terrain, and boundary constraints. |
| `safety.evaluate_return_path` | L1_ANALYSIS | Estimate return-to-home or rally feasibility from current state. |

## Planned Vehicle State Tools

| Tool | Permission | Brief Purpose |
|---|---:|---|
| `vehicle.get_heartbeat_status` | L0_READ | Read mock heartbeat, online/offline, system id, component id. |
| `vehicle.list_connected_vehicles` | L0_READ | List known/connected vehicles for multi-vehicle operations. |
| `vehicle.get_active_vehicle` | L0_READ | Return the currently selected vehicle context. |
| `vehicle.get_flight_readiness` | L1_ANALYSIS | Explain ready/not-ready state and blockers. |
| `vehicle.get_telemetry_snapshot` | L0_READ | Return QGC Fly View-like state snapshot. |
| `vehicle.get_mode_status` | L0_READ | Read flight mode, armed state, failsafe state. |
| `vehicle.get_parameter_summary` | L0_READ | Read selected parameter groups without changing them. |
| `vehicle.detect_state_anomaly` | L1_ANALYSIS | Detect low battery, weak GPS, link degradation, high wind. |
| `vehicle.request_mode_change` | L4_SAFETY_CRITICAL | Create approval request for future mode change. |

## Planned MAVLink Adapter Tools

These tools must decode, inspect, validate, or simulate only. They must not directly control a real vehicle in the MVP.

| Tool | Permission | Brief Purpose |
|---|---:|---|
| `mavlink.decode_message` | L0_READ | Decode one MAVLink message into structured fields. |
| `mavlink.inspect_stream` | L0_READ | Summarize mock MAVLink stream like a MAVLink Inspector. |
| `mavlink.get_message_rates` | L0_READ | Read observed message rates. |
| `mavlink.request_message_interval` | L3_BUSINESS_WRITE | Request message-rate change through approval/mock path. |
| `mavlink.validate_mission_items` | L1_ANALYSIS | Validate mission items against MAVLink constraints. |
| `mavlink.simulate_mission_upload` | L2_DRAFT | Simulate mission upload protocol without touching a real vehicle. |
| `mavlink.simulate_mission_download` | L0_READ | Simulate mission download protocol. |
| `mavlink.get_adapter_capabilities` | L0_READ | Report PX4/ArduPilot/Mock adapter capability flags. |
| `mavlink.check_signing_status` | L1_ANALYSIS | Check mock link signing/security status. |
| `mavlink.build_command_long` | L2_DRAFT | Build command payload for inspection only; do not execute. |

## Planned Log and Diagnostics Tools

| Tool | Permission | Brief Purpose |
|---|---:|---|
| `logs.list_vehicle_logs` | L0_READ | List mock vehicle logs. |
| `logs.request_log_download` | L3_BUSINESS_WRITE | Request log download through approval/workflow path. |
| `diagnostics.run_link_check` | L1_ANALYSIS | Analyze link health and message loss. |
| `diagnostics.run_protocol_check` | L1_ANALYSIS | Analyze protocol compatibility and adapter readiness. |

## Skill Candidates

| Skill | Brief Purpose | Typical Tools |
|---|---|---|
| `qgc_plan_import_skill` | Import QGC `.plan`, validate, and convert to SkyOps mission. | `qgc.plan.parse_plan_file`, `mission.compute_plan_statistics`, `safety.validate_geofence` |
| `qgc_plan_export_skill` | Export SkyOps route draft as QGC `.plan`. | `qgc.plan.export_plan_file`, `mission.validate_mission_items` |
| `survey_grid_planning_skill` | Generate area survey route with camera actions. | `mission.generate_survey_grid`, `mission.insert_camera_actions`, `safety.evaluate_route_risk` |
| `corridor_inspection_skill` | Plan corridor inspection for linear assets. | `mission.generate_corridor_scan`, `mission.compute_plan_statistics`, `safety.generate_rally_points` |
| `geofence_rally_safety_skill` | Draft and validate geofence/rally safety context. | `safety.validate_geofence`, `safety.generate_rally_points`, `safety.evaluate_return_path` |
| `preflight_readiness_skill` | Produce preflight readiness decision and blockers. | `vehicle.get_telemetry_snapshot`, `vehicle.get_flight_readiness`, `safety.run_preflight_check` |
| `flight_state_monitoring_skill` | Monitor Fly View-like state and recommend safe action. | `vehicle.get_telemetry_snapshot`, `vehicle.detect_state_anomaly`, `safety.get_emergency_procedure` |
| `mavlink_diagnostics_skill` | Diagnose protocol stream without controlling aircraft. | `mavlink.inspect_stream`, `vehicle.get_heartbeat_status`, `mavlink.get_message_rates` |
| `mission_upload_approval_skill` | Validate mission and create upload approval request. | `mavlink.validate_mission_items`, `approval.request_approval`, `mavlink.simulate_mission_upload` |
| `parameter_audit_skill` | Audit vehicle parameters without writing changes. | `vehicle.get_parameter_summary`, `mavlink.get_adapter_capabilities` |
| `post_flight_log_analysis_skill` | Analyze logs/media and generate report draft. | `logs.list_vehicle_logs`, `media.run_defect_detection`, `report.generate_report_draft` |
