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
    "safety.bypass_approval",
    "safety.audit_bypass",
    "safety.disable_policy",
}

@dataclass(frozen=True)
class ToolDescriptor:
    name: str
    permission_level: PermissionLevel
    description: str
    category: str
    implementation_status: str = "stub"


def _bulk_descriptors(category: str, specs: list[tuple[str, PermissionLevel, str]]) -> dict[str, ToolDescriptor]:
    """Build stub descriptors for large tool families without real adapters."""

    return {
        name: ToolDescriptor(name, level, description, category)
        for name, level, description in specs
    }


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
    "safety.bypass_approval": ToolDescriptor("safety.bypass_approval", PermissionLevel.L5_FORBIDDEN, "Forbidden attempt to bypass human approval.", "safety"),
    "safety.audit_bypass": ToolDescriptor("safety.audit_bypass", PermissionLevel.L5_FORBIDDEN, "Forbidden attempt to bypass audit logging.", "safety"),
    "safety.disable_policy": ToolDescriptor("safety.disable_policy", PermissionLevel.L5_FORBIDDEN, "Forbidden attempt to disable safety policy.", "safety"),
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


TOOL_DESCRIPTORS.update(
    _bulk_descriptors(
        "perception",
        [
            ("perception.detect_person", PermissionLevel.L1_ANALYSIS, "Detect people in inspection imagery or video frames."),
            ("perception.detect_vehicle", PermissionLevel.L1_ANALYSIS, "Detect vehicles in aerial imagery."),
            ("perception.detect_animal", PermissionLevel.L1_ANALYSIS, "Detect animals or livestock in patrol imagery."),
            ("perception.detect_fire_smoke", PermissionLevel.L1_ANALYSIS, "Detect fire or smoke cues in visual/thermal imagery."),
            ("perception.detect_water_intrusion", PermissionLevel.L1_ANALYSIS, "Detect water intrusion or flooding indicators."),
            ("perception.detect_foreign_object", PermissionLevel.L1_ANALYSIS, "Detect foreign objects on roads, roofs, or solar fields."),
            ("perception.detect_powerline", PermissionLevel.L1_ANALYSIS, "Detect powerlines and cable-like obstacles."),
            ("perception.detect_tower", PermissionLevel.L1_ANALYSIS, "Detect towers, poles, and vertical infrastructure."),
            ("perception.detect_solar_panel", PermissionLevel.L1_ANALYSIS, "Detect solar panel regions for inspection."),
            ("perception.detect_panel_hotspot", PermissionLevel.L1_ANALYSIS, "Detect thermal hotspots on solar panels."),
            ("perception.detect_panel_crack", PermissionLevel.L1_ANALYSIS, "Detect crack-like defects on panels."),
            ("perception.detect_panel_soiling", PermissionLevel.L1_ANALYSIS, "Detect soiling, dust, or contamination on panels."),
            ("perception.detect_panel_shadow", PermissionLevel.L1_ANALYSIS, "Detect shadow occlusion on solar panels."),
            ("perception.detect_panel_missing", PermissionLevel.L1_ANALYSIS, "Detect missing or disconnected panels."),
            ("perception.detect_roof_damage", PermissionLevel.L1_ANALYSIS, "Detect roof damage candidates."),
            ("perception.detect_crack_surface", PermissionLevel.L1_ANALYSIS, "Detect cracks on surfaces or pavement."),
            ("perception.detect_corrosion", PermissionLevel.L1_ANALYSIS, "Detect corrosion candidates on infrastructure."),
            ("perception.detect_leak", PermissionLevel.L1_ANALYSIS, "Detect leak-like visual or thermal patterns."),
            ("perception.segment_scene", PermissionLevel.L1_ANALYSIS, "Segment scene regions for downstream analysis."),
            ("perception.segment_solar_array", PermissionLevel.L1_ANALYSIS, "Segment solar array areas."),
            ("perception.segment_building", PermissionLevel.L1_ANALYSIS, "Segment building footprints from imagery."),
            ("perception.segment_road", PermissionLevel.L1_ANALYSIS, "Segment roads and paved areas."),
            ("perception.segment_water", PermissionLevel.L1_ANALYSIS, "Segment water regions."),
            ("perception.classify_scene", PermissionLevel.L1_ANALYSIS, "Classify scene type such as solar field, road, roof, or water."),
            ("perception.classify_defect", PermissionLevel.L1_ANALYSIS, "Classify detected defect types."),
            ("perception.estimate_object_size", PermissionLevel.L1_ANALYSIS, "Estimate detected object size from image metadata."),
            ("perception.estimate_object_count", PermissionLevel.L1_ANALYSIS, "Count detected object instances."),
            ("perception.estimate_defect_severity", PermissionLevel.L1_ANALYSIS, "Estimate defect severity for review."),
            ("perception.compare_before_after", PermissionLevel.L1_ANALYSIS, "Compare before/after imagery for change detection."),
            ("perception.detect_change", PermissionLevel.L1_ANALYSIS, "Detect visual changes between captures."),
            ("perception.detect_motion_blur", PermissionLevel.L1_ANALYSIS, "Detect motion blur and image quality issues."),
            ("perception.detect_low_light", PermissionLevel.L1_ANALYSIS, "Detect low-light image quality issues."),
            ("perception.detect_overexposure", PermissionLevel.L1_ANALYSIS, "Detect overexposure in imagery."),
            ("perception.detect_thermal_anomaly", PermissionLevel.L1_ANALYSIS, "Detect thermal anomalies."),
            ("perception.fuse_rgb_thermal", PermissionLevel.L1_ANALYSIS, "Fuse RGB and thermal evidence for analysis."),
            ("perception.extract_keyframes", PermissionLevel.L1_ANALYSIS, "Extract keyframes from video for inspection."),
            ("perception.score_image_quality", PermissionLevel.L1_ANALYSIS, "Score image quality for downstream models."),
            ("perception.generate_detection_summary", PermissionLevel.L1_ANALYSIS, "Summarize perception detections."),
            ("perception.redact_sensitive_regions", PermissionLevel.L2_DRAFT, "Draft sensitive-region redaction for review."),
            ("perception.export_annotation_json", PermissionLevel.L2_DRAFT, "Export detection annotations as JSON draft."),
        ],
    )
)

TOOL_DESCRIPTORS.update(
    _bulk_descriptors(
        "tracking",
        [
            ("tracking.initialize_target_track", PermissionLevel.L2_DRAFT, "Initialize a mock target track draft."),
            ("tracking.update_target_track", PermissionLevel.L1_ANALYSIS, "Update target track from new observations."),
            ("tracking.predict_target_position", PermissionLevel.L1_ANALYSIS, "Predict target position from track state."),
            ("tracking.score_track_confidence", PermissionLevel.L1_ANALYSIS, "Score track confidence and continuity."),
            ("tracking.detect_track_loss", PermissionLevel.L1_ANALYSIS, "Detect target track loss."),
            ("tracking.reidentify_target", PermissionLevel.L1_ANALYSIS, "Re-identify a target across frames."),
            ("tracking.associate_detections", PermissionLevel.L1_ANALYSIS, "Associate detections with active tracks."),
            ("tracking.estimate_target_speed", PermissionLevel.L1_ANALYSIS, "Estimate target speed."),
            ("tracking.estimate_target_heading", PermissionLevel.L1_ANALYSIS, "Estimate target heading."),
            ("tracking.generate_follow_route_draft", PermissionLevel.L2_DRAFT, "Generate a follow-route draft without executing control."),
            ("tracking.validate_follow_route", PermissionLevel.L1_ANALYSIS, "Validate follow-route draft safety."),
            ("tracking.define_search_area", PermissionLevel.L2_DRAFT, "Define target search area draft."),
            ("tracking.generate_reacquire_pattern", PermissionLevel.L2_DRAFT, "Generate target reacquisition pattern draft."),
            ("tracking.summarize_track_history", PermissionLevel.L1_ANALYSIS, "Summarize target track history."),
            ("tracking.export_track_geojson", PermissionLevel.L2_DRAFT, "Export track as GeoJSON draft."),
        ],
    )
)

TOOL_DESCRIPTORS.update(
    _bulk_descriptors(
        "planning",
        [
            ("planning.generate_lawnmower_pattern", PermissionLevel.L2_DRAFT, "Generate lawnmower survey pattern draft."),
            ("planning.generate_spiral_pattern", PermissionLevel.L2_DRAFT, "Generate spiral search pattern draft."),
            ("planning.generate_corridor_pattern", PermissionLevel.L2_DRAFT, "Generate corridor inspection pattern draft."),
            ("planning.generate_orbit_pattern", PermissionLevel.L2_DRAFT, "Generate orbit inspection pattern draft."),
            ("planning.generate_perimeter_patrol", PermissionLevel.L2_DRAFT, "Generate perimeter patrol draft."),
            ("planning.split_area_into_tiles", PermissionLevel.L1_ANALYSIS, "Split work area into tiles."),
            ("planning.optimize_waypoint_order", PermissionLevel.L1_ANALYSIS, "Optimize waypoint visiting order."),
            ("planning.optimize_multi_drone_coverage", PermissionLevel.L2_DRAFT, "Draft multi-drone coverage assignment."),
            ("planning.estimate_coverage_gap", PermissionLevel.L1_ANALYSIS, "Estimate coverage gaps."),
            ("planning.estimate_overlap_quality", PermissionLevel.L1_ANALYSIS, "Estimate image overlap quality."),
            ("planning.plan_battery_swap", PermissionLevel.L2_DRAFT, "Draft battery swap schedule."),
            ("planning.plan_dock_return", PermissionLevel.L2_DRAFT, "Draft dock return plan."),
            ("planning.plan_emergency_landing_sites", PermissionLevel.L2_DRAFT, "Draft emergency landing site candidates."),
            ("planning.validate_altitude_band", PermissionLevel.L1_ANALYSIS, "Validate planned altitude band."),
            ("planning.validate_speed_profile", PermissionLevel.L1_ANALYSIS, "Validate planned speed profile."),
            ("planning.validate_camera_overlap", PermissionLevel.L1_ANALYSIS, "Validate planned camera overlap."),
            ("planning.validate_turn_radius", PermissionLevel.L1_ANALYSIS, "Validate turn radius constraints."),
            ("planning.validate_gsd", PermissionLevel.L1_ANALYSIS, "Validate ground sampling distance."),
            ("planning.compute_gsd", PermissionLevel.L1_ANALYSIS, "Compute ground sampling distance."),
            ("planning.compute_sun_angle", PermissionLevel.L1_ANALYSIS, "Compute sun angle for inspection planning."),
            ("planning.compute_shadow_risk", PermissionLevel.L1_ANALYSIS, "Compute shadow risk for inspection windows."),
            ("planning.compute_wind_margin", PermissionLevel.L1_ANALYSIS, "Compute wind safety margin."),
            ("planning.schedule_time_window", PermissionLevel.L2_DRAFT, "Draft execution time window."),
            ("planning.merge_adjacent_missions", PermissionLevel.L2_DRAFT, "Draft merged mission from adjacent tasks."),
            ("planning.generate_task_checklist", PermissionLevel.L2_DRAFT, "Generate task checklist draft."),
            ("planning.export_kml_route", PermissionLevel.L2_DRAFT, "Export route as KML draft."),
            ("planning.export_geojson_route", PermissionLevel.L2_DRAFT, "Export route as GeoJSON draft."),
            ("planning.import_boundary_geojson", PermissionLevel.L0_READ, "Import boundary GeoJSON for planning."),
            ("planning.import_no_fly_zone", PermissionLevel.L0_READ, "Import no-fly-zone data."),
            ("planning.rank_candidate_routes", PermissionLevel.L1_ANALYSIS, "Rank candidate route drafts."),
        ],
    )
)

TOOL_DESCRIPTORS.update(
    _bulk_descriptors(
        "mapping",
        [
            ("mapping.create_slam_session", PermissionLevel.L2_DRAFT, "Create mock SLAM session draft."),
            ("mapping.update_slam_pose", PermissionLevel.L1_ANALYSIS, "Update SLAM pose estimate."),
            ("mapping.close_loop_detection", PermissionLevel.L1_ANALYSIS, "Run loop-closure detection."),
            ("mapping.optimize_pose_graph", PermissionLevel.L1_ANALYSIS, "Optimize pose graph."),
            ("mapping.generate_sparse_point_cloud", PermissionLevel.L2_DRAFT, "Generate sparse point cloud draft."),
            ("mapping.generate_dense_point_cloud", PermissionLevel.L2_DRAFT, "Generate dense point cloud draft."),
            ("mapping.generate_orthomosaic", PermissionLevel.L2_DRAFT, "Generate orthomosaic draft."),
            ("mapping.generate_dsm", PermissionLevel.L2_DRAFT, "Generate digital surface model draft."),
            ("mapping.generate_dtm", PermissionLevel.L2_DRAFT, "Generate digital terrain model draft."),
            ("mapping.georeference_map", PermissionLevel.L1_ANALYSIS, "Georeference mapping output."),
            ("mapping.align_to_site_model", PermissionLevel.L1_ANALYSIS, "Align map to site model."),
            ("mapping.extract_building_footprints", PermissionLevel.L1_ANALYSIS, "Extract building footprints."),
            ("mapping.extract_road_graph", PermissionLevel.L1_ANALYSIS, "Extract road graph."),
            ("mapping.extract_solar_array_layout", PermissionLevel.L1_ANALYSIS, "Extract solar array layout."),
            ("mapping.compute_map_quality", PermissionLevel.L1_ANALYSIS, "Compute map quality metrics."),
            ("mapping.detect_map_gaps", PermissionLevel.L1_ANALYSIS, "Detect coverage gaps in map output."),
            ("mapping.export_las", PermissionLevel.L2_DRAFT, "Export LAS point cloud draft."),
            ("mapping.export_geotiff", PermissionLevel.L2_DRAFT, "Export GeoTIFF draft."),
            ("mapping.export_tileset", PermissionLevel.L2_DRAFT, "Export map tileset draft."),
            ("mapping.create_localization_map", PermissionLevel.L2_DRAFT, "Create localization map draft."),
            ("mapping.match_current_frame_to_map", PermissionLevel.L1_ANALYSIS, "Match current frame to localization map."),
            ("mapping.estimate_map_drift", PermissionLevel.L1_ANALYSIS, "Estimate map drift."),
            ("mapping.validate_ground_control_points", PermissionLevel.L1_ANALYSIS, "Validate ground control points."),
            ("mapping.import_ground_control_points", PermissionLevel.L0_READ, "Import ground control points."),
            ("mapping.generate_contours", PermissionLevel.L2_DRAFT, "Generate contour draft."),
        ],
    )
)

TOOL_DESCRIPTORS.update(
    _bulk_descriptors(
        "navigation",
        [
            ("navigation.estimate_visual_odometry", PermissionLevel.L1_ANALYSIS, "Estimate visual odometry."),
            ("navigation.estimate_optical_flow", PermissionLevel.L1_ANALYSIS, "Estimate optical flow."),
            ("navigation.fuse_gnss_imu", PermissionLevel.L1_ANALYSIS, "Fuse GNSS and IMU state."),
            ("navigation.fuse_vio_gnss", PermissionLevel.L1_ANALYSIS, "Fuse VIO and GNSS state."),
            ("navigation.detect_gnss_spoofing", PermissionLevel.L1_ANALYSIS, "Detect GNSS spoofing indicators."),
            ("navigation.detect_magnetic_interference", PermissionLevel.L1_ANALYSIS, "Detect magnetic interference."),
            ("navigation.estimate_rtk_fix_quality", PermissionLevel.L1_ANALYSIS, "Estimate RTK fix quality."),
            ("navigation.compute_home_vector", PermissionLevel.L1_ANALYSIS, "Compute vector to home."),
            ("navigation.compute_return_energy", PermissionLevel.L1_ANALYSIS, "Compute return-to-home energy estimate."),
            ("navigation.validate_local_position", PermissionLevel.L1_ANALYSIS, "Validate local position quality."),
            ("navigation.predict_link_loss_zone", PermissionLevel.L1_ANALYSIS, "Predict potential link-loss zone."),
            ("navigation.generate_safe_corridor", PermissionLevel.L2_DRAFT, "Generate safe navigation corridor draft."),
            ("navigation.evaluate_obstacle_clearance", PermissionLevel.L1_ANALYSIS, "Evaluate obstacle clearance."),
            ("navigation.plan_relocalization_pattern", PermissionLevel.L2_DRAFT, "Plan relocalization pattern draft."),
            ("navigation.summarize_navigation_health", PermissionLevel.L1_ANALYSIS, "Summarize navigation health."),
        ],
    )
)

TOOL_DESCRIPTORS.update(
    _bulk_descriptors(
        "payload",
        [
            ("payload.check_camera_calibration", PermissionLevel.L1_ANALYSIS, "Check camera calibration status."),
            ("payload.check_thermal_calibration", PermissionLevel.L1_ANALYSIS, "Check thermal calibration status."),
            ("payload.estimate_storage_remaining", PermissionLevel.L0_READ, "Estimate storage remaining."),
            ("payload.estimate_capture_interval", PermissionLevel.L1_ANALYSIS, "Estimate capture interval."),
            ("payload.plan_camera_trigger", PermissionLevel.L2_DRAFT, "Draft camera trigger plan."),
            ("payload.plan_video_capture", PermissionLevel.L2_DRAFT, "Draft video capture plan."),
            ("payload.plan_gimbal_scan", PermissionLevel.L2_DRAFT, "Draft gimbal scan plan."),
            ("payload.validate_camera_settings", PermissionLevel.L1_ANALYSIS, "Validate camera settings."),
            ("payload.validate_thermal_settings", PermissionLevel.L1_ANALYSIS, "Validate thermal settings."),
            ("payload.summarize_payload_health", PermissionLevel.L1_ANALYSIS, "Summarize payload health."),
        ],
    )
)

TOOL_DESCRIPTORS.update(
    _bulk_descriptors(
        "operations",
        [
            ("ops.create_mission_brief", PermissionLevel.L2_DRAFT, "Create mission brief draft."),
            ("ops.create_shift_handover", PermissionLevel.L2_DRAFT, "Create shift handover draft."),
            ("ops.create_incident_ticket", PermissionLevel.L3_BUSINESS_WRITE, "Create incident ticket after approval."),
            ("ops.update_task_status", PermissionLevel.L3_BUSINESS_WRITE, "Update task status after approval."),
            ("ops.link_evidence_to_task", PermissionLevel.L2_DRAFT, "Draft evidence-to-task linkage."),
            ("ops.rank_task_priority", PermissionLevel.L1_ANALYSIS, "Rank task priority."),
            ("ops.estimate_operator_workload", PermissionLevel.L1_ANALYSIS, "Estimate operator workload."),
            ("ops.generate_operator_checklist", PermissionLevel.L2_DRAFT, "Generate operator checklist draft."),
            ("ops.summarize_active_missions", PermissionLevel.L0_READ, "Summarize active missions."),
            ("ops.summarize_pending_approvals", PermissionLevel.L0_READ, "Summarize pending approvals."),
        ],
    )
)

TOOL_DESCRIPTORS.update(
    _bulk_descriptors(
        "diagnostics",
        [
            ("diagnostics.run_battery_health_check", PermissionLevel.L1_ANALYSIS, "Analyze battery health."),
            ("diagnostics.run_motor_health_check", PermissionLevel.L1_ANALYSIS, "Analyze motor health."),
            ("diagnostics.run_esc_health_check", PermissionLevel.L1_ANALYSIS, "Analyze ESC health."),
            ("diagnostics.run_sensor_health_check", PermissionLevel.L1_ANALYSIS, "Analyze sensor health."),
            ("diagnostics.run_storage_health_check", PermissionLevel.L1_ANALYSIS, "Analyze storage health."),
            ("diagnostics.run_payload_link_check", PermissionLevel.L1_ANALYSIS, "Analyze payload link health."),
            ("diagnostics.run_rtk_base_check", PermissionLevel.L1_ANALYSIS, "Analyze RTK base station health."),
            ("diagnostics.run_dock_health_check", PermissionLevel.L1_ANALYSIS, "Analyze dock health."),
            ("diagnostics.run_charging_health_check", PermissionLevel.L1_ANALYSIS, "Analyze charging health."),
            ("diagnostics.generate_health_summary", PermissionLevel.L1_ANALYSIS, "Generate health summary."),
            ("logs.query_audit_events", PermissionLevel.L0_READ, "Query audit event metadata."),
            ("logs.query_tool_traces", PermissionLevel.L0_READ, "Query tool trace metadata."),
            ("logs.summarize_flight_log", PermissionLevel.L1_ANALYSIS, "Summarize flight log."),
            ("logs.summarize_mission_log", PermissionLevel.L1_ANALYSIS, "Summarize mission log."),
            ("logs.detect_log_anomalies", PermissionLevel.L1_ANALYSIS, "Detect anomalies in logs."),
        ],
    )
)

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
