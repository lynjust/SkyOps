"""Plan-first mission helpers for QGC-compatible draft artifacts.

This module intentionally stays adapter-free. It converts operator intent into
MissionSpec, deterministic survey waypoints, QGC .plan JSON, and validation
results that can be reviewed before any MAVLink upload exists.
"""

from __future__ import annotations

import math
from typing import Any, Literal

from pydantic import BaseModel, Field


class Coordinate(BaseModel):
    lat: float
    lng: float


class MissionSpec(BaseModel):
    mission_id: str = "mission_spec_001"
    site_id: str = "solar_site_A"
    mission_type: str = "solar_inspection"
    altitude_m: float = Field(default=80.0, ge=20.0, le=120.0)
    speed_m_s: float = Field(default=5.0, ge=1.0, le=15.0)
    overlap: float = Field(default=0.75, ge=0.1, le=0.95)
    payloads: list[str] = Field(default_factory=lambda: ["rgb", "thermal"])
    camera_action: Literal["none", "take_photo_interval", "start_video"] = "take_photo_interval"
    gimbal_pitch_deg: float = Field(default=-90.0, ge=-120.0, le=30.0)
    return_policy: Literal["rtl_after_complete", "land_at_final_waypoint"] = "rtl_after_complete"
    boundary: list[Coordinate] = Field(default_factory=list)
    home: Coordinate = Field(default_factory=lambda: Coordinate(lat=31.1, lng=121.2))


class MissionValidationResult(BaseModel):
    valid: bool
    status: Literal["passed", "needs_review", "failed"]
    violations: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    battery_required_percent: float
    estimated_duration_min: float
    waypoint_count: int
    geofence_clearance_m: float
    altitude_m: float


SITE_BOUNDARIES: dict[str, list[Coordinate]] = {
    "solar_site_A": [
        Coordinate(lat=31.1000, lng=121.2000),
        Coordinate(lat=31.1000, lng=121.2072),
        Coordinate(lat=31.1048, lng=121.2072),
        Coordinate(lat=31.1048, lng=121.2000),
    ],
    "security_site_A": [
        Coordinate(lat=31.0900, lng=121.1900),
        Coordinate(lat=31.0900, lng=121.1950),
        Coordinate(lat=31.0940, lng=121.1950),
        Coordinate(lat=31.0940, lng=121.1900),
    ],
}


def build_mission_spec(arguments: dict[str, Any]) -> dict[str, Any]:
    spec = MissionSpec(
        mission_id=str(arguments.get("mission_id") or arguments.get("task_id") or "mission_spec_001"),
        site_id=str(arguments.get("site_id") or "solar_site_A"),
        mission_type=str(arguments.get("mission_type") or "solar_inspection"),
        altitude_m=float(arguments.get("altitude_m", 80.0)),
        speed_m_s=float(arguments.get("speed_m_s", 5.0)),
        overlap=float(arguments.get("overlap", 0.75)),
        payloads=[str(item) for item in arguments.get("payloads", ["rgb", "thermal"])],
        camera_action=arguments.get("camera_action", "take_photo_interval"),
        gimbal_pitch_deg=float(arguments.get("gimbal_pitch_deg", -90.0)),
        return_policy=arguments.get("return_policy", "rtl_after_complete"),
        boundary=_coerce_boundary(arguments.get("boundary"), str(arguments.get("site_id") or "solar_site_A")),
        home=_coerce_coordinate(arguments.get("home"), Coordinate(lat=31.1, lng=121.2)),
    )
    return spec.model_dump()


def generate_survey_grid(arguments: dict[str, Any]) -> dict[str, Any]:
    spec = _spec_from_arguments(arguments)
    boundary = spec.boundary or SITE_BOUNDARIES.get(spec.site_id, SITE_BOUNDARIES["solar_site_A"])
    min_lat, max_lat, min_lng, max_lng = _bounds(boundary)
    rows = max(4, min(12, int(round(4 + spec.overlap * 6))))
    waypoints: list[dict[str, Any]] = []
    for row in range(rows):
        lat = min_lat + (max_lat - min_lat) * row / max(rows - 1, 1)
        lng_pair = (min_lng, max_lng) if row % 2 == 0 else (max_lng, min_lng)
        for lng in lng_pair:
            waypoints.append(
                {
                    "seq": len(waypoints),
                    "lat": round(lat, 7),
                    "lng": round(lng, 7),
                    "alt": spec.altitude_m,
                    "speed_m_s": spec.speed_m_s,
                    "frame": "GLOBAL_RELATIVE_ALT",
                }
            )
    stats = compute_plan_statistics({"mission_spec": spec.model_dump(), "waypoints": waypoints})
    return {
        "mission_spec": spec.model_dump(),
        "route_type": "survey_grid",
        "waypoints": waypoints,
        "waypoint_count": len(waypoints),
        "estimated_duration_min": stats["estimated_duration_min"],
        "estimated_battery_usage_percent": stats["battery_required_percent"],
    }


def insert_camera_actions(arguments: dict[str, Any]) -> dict[str, Any]:
    spec = _spec_from_arguments(arguments)
    waypoints = _coerce_waypoints(arguments)
    if spec.camera_action == "none":
        actions: list[dict[str, Any]] = []
    elif spec.camera_action == "start_video":
        actions = [{"seq": 0, "type": "camera_start_video"}, {"seq": max(len(waypoints) - 1, 0), "type": "camera_stop_video"}]
    else:
        interval_m = float(arguments.get("photo_interval_m", 25))
        actions = [{"seq": idx, "type": "camera_photo_interval", "distance_m": interval_m} for idx in range(0, len(waypoints), 2)]
    return {"mission_spec": spec.model_dump(), "waypoints": waypoints, "camera_actions": actions}


def insert_gimbal_actions(arguments: dict[str, Any]) -> dict[str, Any]:
    spec = _spec_from_arguments(arguments)
    waypoints = _coerce_waypoints(arguments)
    actions = [{"seq": 0, "type": "gimbal_pitch", "pitch_deg": spec.gimbal_pitch_deg}]
    return {"mission_spec": spec.model_dump(), "waypoints": waypoints, "gimbal_actions": actions}


def generate_geofence(arguments: dict[str, Any]) -> dict[str, Any]:
    spec = _spec_from_arguments(arguments)
    boundary = spec.boundary or SITE_BOUNDARIES.get(spec.site_id, SITE_BOUNDARIES["solar_site_A"])
    return {
        "mission_spec": spec.model_dump(),
        "geofence": {
            "version": 2,
            "circles": [],
            "polygons": [{"inclusion": True, "polygon": [[point.lat, point.lng] for point in boundary]}],
        },
    }


def generate_rally_points(arguments: dict[str, Any]) -> dict[str, Any]:
    spec = _spec_from_arguments(arguments)
    boundary = spec.boundary or SITE_BOUNDARIES.get(spec.site_id, SITE_BOUNDARIES["solar_site_A"])
    center = _center(boundary)
    return {
        "mission_spec": spec.model_dump(),
        "rally_points": [
            {"lat": spec.home.lat, "lng": spec.home.lng, "alt": spec.altitude_m},
            {"lat": round(center.lat, 7), "lng": round(center.lng, 7), "alt": spec.altitude_m},
        ],
    }


def validate_mission_items(arguments: dict[str, Any]) -> dict[str, Any]:
    spec = _spec_from_arguments(arguments)
    waypoints = _coerce_waypoints(arguments)
    boundary = spec.boundary or SITE_BOUNDARIES.get(spec.site_id, SITE_BOUNDARIES["solar_site_A"])
    stats = compute_plan_statistics({"mission_spec": spec.model_dump(), "waypoints": waypoints})
    violations: list[str] = []
    warnings: list[str] = []
    if not waypoints:
        violations.append("mission must contain at least one waypoint")
    if spec.altitude_m < 30:
        warnings.append("altitude below 30m may reduce safety margin")
    if spec.altitude_m > 120:
        violations.append("altitude exceeds configured 120m ceiling")
    outside = [wp for wp in waypoints if not _point_in_bounds(float(wp["lat"]), float(wp["lng"]), boundary)]
    if outside:
        violations.append(f"{len(outside)} waypoint(s) outside site geofence")
    if stats["battery_required_percent"] > float(arguments.get("battery_available_percent", 75)):
        violations.append("estimated battery requirement exceeds available battery")
    elif stats["battery_required_percent"] > 60:
        warnings.append("battery margin requires operator review")
    status: Literal["passed", "needs_review", "failed"] = "failed" if violations else "needs_review" if warnings else "passed"
    clearance = 0.0 if outside else 35.0
    result = MissionValidationResult(
        valid=not violations,
        status=status,
        violations=violations,
        warnings=warnings,
        battery_required_percent=stats["battery_required_percent"],
        estimated_duration_min=stats["estimated_duration_min"],
        waypoint_count=len(waypoints),
        geofence_clearance_m=clearance,
        altitude_m=spec.altitude_m,
    )
    return result.model_dump()


def validate_geofence(arguments: dict[str, Any]) -> dict[str, Any]:
    result = validate_mission_items(arguments)
    return {
        "valid": result["valid"],
        "status": result["status"],
        "violations": [item for item in result["violations"] if "geofence" in item or "outside" in item],
        "geofence_clearance_m": result["geofence_clearance_m"],
    }


def compute_plan_statistics(arguments: dict[str, Any]) -> dict[str, Any]:
    spec = _spec_from_arguments(arguments)
    waypoints = _coerce_waypoints(arguments)
    distance_m = 0.0
    for prev, cur in zip(waypoints, waypoints[1:], strict=False):
        distance_m += _distance_m(float(prev["lat"]), float(prev["lng"]), float(cur["lat"]), float(cur["lng"]))
    estimated_duration_min = round((distance_m / max(spec.speed_m_s, 1.0)) / 60 + len(waypoints) * 0.08, 2)
    battery = round(min(95.0, 18.0 + estimated_duration_min * 0.9 + len(waypoints) * 0.15), 2)
    return {
        "waypoint_count": len(waypoints),
        "route_distance_m": round(distance_m, 2),
        "estimated_duration_min": estimated_duration_min,
        "battery_required_percent": battery,
    }


def export_qgc_plan(arguments: dict[str, Any]) -> dict[str, Any]:
    spec = _spec_from_arguments(arguments)
    waypoints = _coerce_waypoints(arguments)
    geofence = arguments.get("geofence") or generate_geofence({"mission_spec": spec.model_dump()})["geofence"]
    rally_points = arguments.get("rally_points") or generate_rally_points({"mission_spec": spec.model_dump()})["rally_points"]
    items: list[dict[str, Any]] = []
    for idx, wp in enumerate(waypoints):
        command = 16
        if idx == 0:
            command = 22
        items.append(
            {
                "AMSLAltAboveTerrain": None,
                "Altitude": float(wp.get("alt", spec.altitude_m)),
                "AltitudeMode": 1,
                "autoContinue": True,
                "command": command,
                "doJumpId": idx + 1,
                "frame": 3,
                "params": [0, 0, 0, None, float(wp["lat"]), float(wp["lng"]), float(wp.get("alt", spec.altitude_m))],
                "type": "SimpleItem",
            }
        )
    plan = {
        "fileType": "Plan",
        "geoFence": geofence,
        "groundStation": "QGroundControl",
        "mission": {
            "cruiseSpeed": spec.speed_m_s,
            "firmwareType": 12,
            "globalPlanAltitudeMode": 1,
            "hoverSpeed": spec.speed_m_s,
            "items": items,
            "plannedHomePosition": [spec.home.lat, spec.home.lng, spec.altitude_m],
            "vehicleType": 2,
            "version": 2,
        },
        "rallyPoints": {"points": [[item["lat"], item["lng"], item["alt"]] for item in rally_points], "version": 2},
        "version": 1,
    }
    return {"mission_spec": spec.model_dump(), "plan_json": plan, "item_count": len(items), "review_required": True}


def parse_qgc_plan(arguments: dict[str, Any]) -> dict[str, Any]:
    plan = arguments.get("plan_json") or {}
    mission = plan.get("mission") if isinstance(plan, dict) else {}
    items = mission.get("items", []) if isinstance(mission, dict) else []
    waypoints = []
    for item in items:
        if not isinstance(item, dict):
            continue
        params = item.get("params", [])
        if len(params) >= 7 and params[4] is not None and params[5] is not None:
            waypoints.append({"lat": float(params[4]), "lng": float(params[5]), "alt": float(params[6]), "seq": len(waypoints)})
    spec = build_mission_spec(
        {
            "mission_id": arguments.get("mission_id", "parsed_plan"),
            "site_id": arguments.get("site_id", "solar_site_A"),
            "altitude_m": waypoints[0]["alt"] if waypoints else 80,
            "speed_m_s": mission.get("cruiseSpeed", 5.0) if isinstance(mission, dict) else 5.0,
        }
    )
    return {"mission_spec": spec, "waypoints": waypoints, "item_count": len(items), "file_type": plan.get("fileType") if isinstance(plan, dict) else None}


def _spec_from_arguments(arguments: dict[str, Any]) -> MissionSpec:
    payload = arguments.get("mission_spec") if isinstance(arguments.get("mission_spec"), dict) else arguments
    return MissionSpec(**build_mission_spec(payload))


def _coerce_waypoints(arguments: dict[str, Any]) -> list[dict[str, Any]]:
    raw = arguments.get("waypoints")
    if raw is None and isinstance(arguments.get("route"), dict):
        raw = arguments["route"].get("waypoints")
    if raw is None and isinstance(arguments.get("survey_grid"), dict):
        raw = arguments["survey_grid"].get("waypoints")
    return [dict(item) for item in raw] if isinstance(raw, list) else []


def _coerce_boundary(value: Any, site_id: str) -> list[Coordinate]:
    if isinstance(value, list) and value:
        return [_coerce_coordinate(item, Coordinate(lat=31.1, lng=121.2)) for item in value]
    return SITE_BOUNDARIES.get(site_id, SITE_BOUNDARIES["solar_site_A"])


def _coerce_coordinate(value: Any, fallback: Coordinate) -> Coordinate:
    if isinstance(value, dict):
        return Coordinate(lat=float(value.get("lat", fallback.lat)), lng=float(value.get("lng", fallback.lng)))
    if isinstance(value, list | tuple) and len(value) >= 2:
        return Coordinate(lat=float(value[0]), lng=float(value[1]))
    return fallback


def _bounds(boundary: list[Coordinate]) -> tuple[float, float, float, float]:
    return min(p.lat for p in boundary), max(p.lat for p in boundary), min(p.lng for p in boundary), max(p.lng for p in boundary)


def _center(boundary: list[Coordinate]) -> Coordinate:
    return Coordinate(lat=sum(p.lat for p in boundary) / len(boundary), lng=sum(p.lng for p in boundary) / len(boundary))


def _point_in_bounds(lat: float, lng: float, boundary: list[Coordinate]) -> bool:
    min_lat, max_lat, min_lng, max_lng = _bounds(boundary)
    return min_lat <= lat <= max_lat and min_lng <= lng <= max_lng


def _distance_m(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    lat_m = (lat2 - lat1) * 111_320
    lng_m = (lng2 - lng1) * 111_320 * math.cos(math.radians((lat1 + lat2) / 2))
    return math.hypot(lat_m, lng_m)
