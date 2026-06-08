"""
SkyOps detailed comment: Defines core SkyOps domain contracts. The models and adapter interfaces in this file describe stable data boundaries between the dashboard, agents, MCP tools, and future drone integrations.
"""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, Field


class PermissionLevel(str, Enum):
    L0_READ = "L0_READ"
    L1_ANALYSIS = "L1_ANALYSIS"
    L2_DRAFT = "L2_DRAFT"
    L3_BUSINESS_WRITE = "L3_BUSINESS_WRITE"
    L4_SAFETY_CRITICAL = "L4_SAFETY_CRITICAL"
    L5_FORBIDDEN = "L5_FORBIDDEN"


class ToolCallResult(BaseModel):
    tool_name: str
    status: Literal["success", "failed", "blocked", "approval_required"]
    data: dict[str, Any] = Field(default_factory=dict)
    message: str | None = None
    approval_id: str | None = None


class AgentChatRequest(BaseModel):
    user_id: str
    message: str
    context: dict[str, Any] = Field(default_factory=dict)
    conversation_id: str | None = None


class AgentChatResponse(BaseModel):
    conversation_id: str
    message: str
    structured_result: dict[str, Any] = Field(default_factory=dict)


class MissionTask(BaseModel):
    task_id: str
    task_type: str
    site_id: str
    title: str
    created_by: str
    priority: str = "normal"
    status: str = "draft"
    scheduled_start_time: datetime | None = None
    required_payloads: list[str] = Field(default_factory=list)
    expected_outputs: list[str] = Field(default_factory=list)


class MissionPlan(BaseModel):
    mission_plan_id: str
    task_id: str
    route_type: str
    waypoints: list[dict[str, Any]]
    altitude_m: float
    estimated_duration_min: float
    estimated_battery_usage_percent: float
    risk_level: str
    approval_status: str = "pending"


class Drone(BaseModel):
    drone_id: str
    name: str
    model: str
    status: str
    battery_percent: float
    gps_status: str
    rtk_status: str
    payloads: list[str]
    maintenance_status: str = "ok"


class TelemetryEvent(BaseModel):
    event_id: str = "evt_001"
    flight_id: str
    drone_id: str = "uav_001"
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    battery_percent: float
    altitude_m: float = 80
    ground_speed_mps: float = 8
    link_quality: float
    gps_satellites: int = 18
    distance_to_home_m: float
    wind_speed_mps: float | None = None
    current_waypoint: int | None = None
    total_waypoints: int | None = None


class Finding(BaseModel):
    finding_id: str
    flight_id: str
    finding_type: str
    risk_level: str
    confidence: float
    evidence_uri: str | None = None
    review_status: str = "pending"


class Report(BaseModel):
    report_id: str
    flight_id: str
    report_type: str
    title: str
    status: str = "draft"
    summary: str | None = None
    file_uri: str | None = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class ApprovalRequest(BaseModel):
    approval_id: str
    requested_by_agent: str
    tool_name: str
    action_summary: str
    risk_level: str
    status: str = "pending"
    approved_by: str | None = None
    approved_at: datetime | None = None


class AgentToolCallLog(BaseModel):
    tool_call_id: str
    agent_name: str
    tool_name: str
    arguments: dict[str, Any]
    result_summary: str | None = None
    permission_level: str
    approval_id: str | None = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
