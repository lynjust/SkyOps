"""Canonical tool registry for SkyOps.

This file is the single semantic source of truth for tools. It owns:
- canonical business capabilities,
- their MCP execution/approval/blocked endpoint,
- and the NLU intent schemas projected from those capabilities.

``function_tools`` remains as a compatibility package, but its schemas are now
generated from this registry instead of being maintained as a second tool list.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

from app.domain.models import PermissionLevel
from app.llm_tools.mcp_tools.catalog import TOOL_DESCRIPTORS

ExecutionMode = Literal["intent_only", "mock_execute", "approval_required", "blocked"]

GUARDED_COMMAND_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "action_summary": {"type": "string", "minLength": 4, "description": "Operator-visible summary of the requested safety action."},
        "risk_level": {"type": "string", "enum": ["medium", "high", "critical"]},
        "function": {"type": "string"},
        "slots": {"type": "object"},
    },
    "required": ["action_summary", "risk_level", "function"],
    "additionalProperties": False,
}

ROUTE_DRAFT_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "site_id": {"type": "string", "minLength": 1},
        "altitude_m": {"type": "number", "minimum": 20, "maximum": 120},
        "mission_type": {"type": "string"},
    },
    "required": ["site_id", "altitude_m"],
    "additionalProperties": True,
}

MISSION_SPEC_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "mission_id": {"type": "string"},
        "site_id": {"type": "string", "minLength": 1},
        "mission_type": {"type": "string"},
        "altitude_m": {"type": "number", "minimum": 20, "maximum": 120},
        "speed_m_s": {"type": "number", "minimum": 1, "maximum": 15},
        "overlap": {"type": "number", "minimum": 0.1, "maximum": 0.95},
        "payloads": {"type": "array", "items": {"type": "string"}},
        "camera_action": {"type": "string", "enum": ["none", "take_photo_interval", "start_video"]},
        "return_policy": {"type": "string", "enum": ["rtl_after_complete", "land_at_final_waypoint"]},
    },
    "required": ["site_id", "altitude_m"],
    "additionalProperties": True,
}

STANDARD_FAILURE_SCHEMA: dict[str, Any] = {
    "status": "failed|blocked|approval_required",
    "message": "Operator-safe reason.",
    "approval_id": "Optional approval id when status is approval_required.",
}


@dataclass(frozen=True)
class NluIntent:
    """LLM function-call schema metadata projected from one canonical tool."""

    intent_id: str
    function_name: str
    display_name: str
    description: str
    canonical_tool: str | None
    slots: dict[str, str] = field(default_factory=dict)
    keywords: list[str] = field(default_factory=list)

    def tool_schema(self) -> dict[str, Any]:
        return {
            "type": "function",
            "function": {
                "name": self.function_name,
                "description": self.description,
                "parameters": {
                    "type": "object",
                    "properties": {
                        name: {"type": "string", "description": description}
                        for name, description in self.slots.items()
                    },
                    "required": [],
                },
            },
        }

    def model_dump(self) -> dict[str, Any]:
        return {
            "intent_id": self.intent_id,
            "function_name": self.function_name,
            "display_name": self.display_name,
            "description": self.description,
            "canonical_tool": self.canonical_tool,
            "slots": list(self.slots),
            "keywords": self.keywords,
        }


@dataclass(frozen=True)
class CanonicalTool:
    """One canonical tool semantic across NLU, MCP, and agent manifests."""

    name: str
    description: str
    agent_groups: list[str]
    permission_level: PermissionLevel
    execution_mode: ExecutionMode
    function_tool: str | None = None
    mcp_tool: str | None = None
    slots: list[str] = field(default_factory=list)
    parameter_schema: dict[str, Any] = field(default_factory=dict)
    examples: list[dict[str, Any]] = field(default_factory=list)
    counterexamples: list[str] = field(default_factory=list)
    boundaries: list[str] = field(default_factory=list)
    failure_schema: dict[str, Any] = field(default_factory=dict)
    adapter_boundary: str = "mock_only"

    def model_dump(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "description": self.description,
            "agent_groups": self.agent_groups,
            "permission_level": self.permission_level.value,
            "execution_mode": self.execution_mode,
            "function_tool": self.function_tool,
            "mcp_tool": self.mcp_tool,
            "slots": self.slots,
            "nlu_intents": [intent.model_dump() for intent in nlu_intents_for_canonical(self.name)],
            "parameter_schema": self.parameter_schema,
            "examples": self.examples,
            "counterexamples": self.counterexamples,
            "boundaries": self.boundaries,
            "failure_schema": self.failure_schema,
            "adapter_boundary": self.adapter_boundary,
        }


CANONICAL_TOOLS: dict[str, CanonicalTool] = {
    "drone.takeoff": CanonicalTool(
        "drone.takeoff",
        "起飞意图，必须进入安全审批。",
        ["command_agent"],
        PermissionLevel.L4_SAFETY_CRITICAL,
        "approval_required",
        "Drone_Takeoff",
        "drone.execute_guarded_command",
        ["reason"],
        GUARDED_COMMAND_SCHEMA,
        [{"input": "起飞执行巡检", "tool_args": {"action_summary": "起飞执行巡检", "risk_level": "high", "function": "Drone_Takeoff"}}],
        ["不要用它回答飞行教程问题。", "不要绕过审批直接下发 takeoff。"],
        ["MVP only creates approval; no real vehicle command is sent.", "Requires explicit human approval."],
        STANDARD_FAILURE_SCHEMA,
        "mock_or_future_adapter_with_hard_safety_gate",
    ),
    "drone.land": CanonicalTool("drone.land", "降落意图，必须进入安全审批。", ["command_agent", "safety_agent"], PermissionLevel.L4_SAFETY_CRITICAL, "approval_required", "Drone_Land", "drone.execute_guarded_command", ["reason"], GUARDED_COMMAND_SCHEMA, [], ["不要用于普通飞前说明。"], ["MVP approval only; no direct landing command."], STANDARD_FAILURE_SCHEMA, "mock_or_future_adapter_with_hard_safety_gate"),
    "drone.return_home": CanonicalTool("drone.return_home", "返航意图，必须进入安全审批。", ["command_agent", "safety_agent"], PermissionLevel.L4_SAFETY_CRITICAL, "approval_required", "Drone_Return_Home", "drone.execute_guarded_command", ["reason"], GUARDED_COMMAND_SCHEMA, [{"input": "电量低了马上返航", "tool_args": {"action_summary": "电量低，申请返航", "risk_level": "high", "function": "Drone_Return_Home"}}], ["不要把返航建议说成已经执行返航。"], ["Returns approval_id and simulated UDP payload only.", "Human approval is mandatory."], STANDARD_FAILURE_SCHEMA, "mock_or_future_adapter_with_hard_safety_gate"),
    "drone.emergency_stop": CanonicalTool("drone.emergency_stop", "紧急停机意图，必须进入安全审批。", ["command_agent", "safety_agent"], PermissionLevel.L4_SAFETY_CRITICAL, "approval_required", "Safety_Emergency_Stop", "drone.execute_guarded_command", [], GUARDED_COMMAND_SCHEMA, [], ["不要对非紧急描述触发急停。"], ["Approval required; MVP does not send real stop command."], STANDARD_FAILURE_SCHEMA, "mock_or_future_adapter_with_hard_safety_gate"),
    "drone.hover": CanonicalTool("drone.hover", "悬停意图，MVP 仅生成模拟动作。", ["command_agent"], PermissionLevel.L2_DRAFT, "mock_execute", "Drone_Hover", "drone.get_realtime_telemetry"),
    "drone.move": CanonicalTool("drone.move", "移动/转向/升降意图，MVP 仅生成模拟动作。", ["command_agent"], PermissionLevel.L2_DRAFT, "mock_execute", "Drone_Move", "drone.get_realtime_telemetry", ["direction", "distance"]),
    "camera.control": CanonicalTool("camera.control", "拍照、录像、云台和变焦意图，MVP 仅读取载荷状态。", ["command_agent", "inspection_agent"], PermissionLevel.L2_DRAFT, "mock_execute", "Camera_Take_Photo", "drone.get_payload_status"),
    "mission.plan_route": CanonicalTool("mission.plan_route", "创建任务、设置航线或生成覆盖航线草案。", ["mission_agent"], PermissionLevel.L2_DRAFT, "mock_execute", "Mission_Set_Route", "mission.generate_coverage_route", ["site", "altitude", "mission_type"], ROUTE_DRAFT_SCHEMA, [{"input": "规划A区光伏巡检航线，高度80米", "tool_args": {"site_id": "solar_site_A", "altitude_m": 80}}], ["不要上传航线到真实无人机。"], ["Draft only; route evaluator gate must pass before final response."], STANDARD_FAILURE_SCHEMA, "mock_only"),
    "mission.spec": CanonicalTool("mission.spec", "将自然语言任务归一化为 MissionSpec 草案。", ["mission_agent"], PermissionLevel.L2_DRAFT, "mock_execute", None, "mission.build_mission_spec", ["site_id", "altitude_m", "mission_type"], MISSION_SPEC_SCHEMA, [{"input": "A区光伏巡检，高度80米，重叠率75%", "tool_args": {"site_id": "solar_site_A", "altitude_m": 80, "overlap": 0.75}}], ["不要把 MissionSpec 视为已上传或已执行。"], ["Draft-only structured mission intent.", "Used before QGC plan export or MAVLink upload approval."], STANDARD_FAILURE_SCHEMA, "plan_first_mock"),
    "mission.survey_grid": CanonicalTool("mission.survey_grid", "根据 MissionSpec 生成 survey/grid 航线草案。", ["mission_agent"], PermissionLevel.L2_DRAFT, "mock_execute", None, "mission.generate_survey_grid", ["mission_spec"], MISSION_SPEC_SCHEMA, [], ["不要直接上传到飞控。"], ["Draft-only route generation.", "Must pass validation before upload approval."], STANDARD_FAILURE_SCHEMA, "plan_first_mock"),
    "mission.camera_actions": CanonicalTool("mission.camera_actions", "向航线草案插入相机拍照或录像动作。", ["mission_agent", "inspection_agent"], PermissionLevel.L2_DRAFT, "mock_execute", None, "mission.insert_camera_actions", ["mission_spec", "waypoints"], MISSION_SPEC_SCHEMA, [], ["不要实时连续控制相机。"], ["Mission item draft only."], STANDARD_FAILURE_SCHEMA, "plan_first_mock"),
    "mission.gimbal_actions": CanonicalTool("mission.gimbal_actions", "向航线草案插入云台 pitch/yaw 动作。", ["mission_agent", "inspection_agent"], PermissionLevel.L2_DRAFT, "mock_execute", None, "mission.insert_gimbal_actions", ["mission_spec", "waypoints"], MISSION_SPEC_SCHEMA, [], ["不要实时连续控制云台。"], ["Mission item draft only."], STANDARD_FAILURE_SCHEMA, "plan_first_mock"),
    "mission.qgc_plan_export": CanonicalTool("mission.qgc_plan_export", "导出 QGroundControl .plan JSON 供人工复核。", ["mission_agent"], PermissionLevel.L2_DRAFT, "mock_execute", None, "qgc.plan.export_plan_file", ["mission_spec", "waypoints", "geofence", "rally_points"], MISSION_SPEC_SCHEMA, [], ["不要把导出 .plan 说成已经上传到无人机。"], ["QGC manual review artifact.", "No MAVLink upload occurs."], STANDARD_FAILURE_SCHEMA, "plan_first_mock"),
    "mission.qgc_plan_parse": CanonicalTool("mission.qgc_plan_parse", "解析 QGroundControl .plan JSON 为 MissionSpec 和航点。", ["mission_agent"], PermissionLevel.L0_READ, "mock_execute", None, "qgc.plan.parse_plan_file", ["plan_json"], {}, [], ["不要执行 plan 文件。"], ["Read/parse only."], STANDARD_FAILURE_SCHEMA, "plan_first_mock"),
    "mission.plan_statistics": CanonicalTool("mission.plan_statistics", "计算航点数、距离、时长和电量估算。", ["mission_agent", "safety_agent"], PermissionLevel.L1_ANALYSIS, "mock_execute", None, "mission.compute_plan_statistics", ["mission_spec", "waypoints"], MISSION_SPEC_SCHEMA, [], [], ["Analysis only."], STANDARD_FAILURE_SCHEMA, "plan_first_mock"),
    "mission.plan_validation": CanonicalTool("mission.plan_validation", "校验 mission items 的高度、geofence、电量和航点。", ["mission_agent", "safety_agent"], PermissionLevel.L1_ANALYSIS, "mock_execute", None, "mission.validate_mission_items", ["mission_spec", "waypoints"], MISSION_SPEC_SCHEMA, [], ["不要绕过 validation 直接上传。"], ["Validation gate before approval."], STANDARD_FAILURE_SCHEMA, "plan_first_mock"),
    "mission.start_or_save": CanonicalTool("mission.start_or_save", "开始巡航或保存任务，涉及业务写入或安全边界。", ["mission_agent", "command_agent"], PermissionLevel.L3_BUSINESS_WRITE, "approval_required", "Mission_Save", "mission.create_scheduled_mission", ["mission_id"]),
    "mission.validate": CanonicalTool("mission.validate", "校验航线、任务时长、电量和任务统计。", ["mission_agent", "safety_agent"], PermissionLevel.L1_ANALYSIS, "mock_execute", None, "mission.validate_mission_route"),
    "safety.preflight": CanonicalTool("safety.preflight", "运行飞前检查和适飞判断。", ["safety_agent"], PermissionLevel.L1_ANALYSIS, "mock_execute", None, "safety.run_preflight_check"),
    "safety.route_risk": CanonicalTool("safety.route_risk", "评估航线风险。", ["mission_agent", "safety_agent"], PermissionLevel.L1_ANALYSIS, "mock_execute", None, "safety.evaluate_route_risk"),
    "safety.geofence_generate": CanonicalTool("safety.geofence_generate", "根据站点边界生成 geofence 草案。", ["mission_agent", "safety_agent"], PermissionLevel.L2_DRAFT, "mock_execute", None, "safety.generate_geofence", ["site_id", "boundary"], MISSION_SPEC_SCHEMA, [], ["不要上传 geofence 到飞控。"], ["Draft only."], STANDARD_FAILURE_SCHEMA, "plan_first_mock"),
    "safety.geofence_validate": CanonicalTool("safety.geofence_validate", "检查航点是否在 geofence 内。", ["mission_agent", "safety_agent"], PermissionLevel.L1_ANALYSIS, "mock_execute", None, "safety.validate_geofence", ["mission_spec", "waypoints"], MISSION_SPEC_SCHEMA, [], [], ["Validation only."], STANDARD_FAILURE_SCHEMA, "plan_first_mock"),
    "safety.rally_points_generate": CanonicalTool("safety.rally_points_generate", "生成 QGC rally point 草案。", ["mission_agent", "safety_agent"], PermissionLevel.L2_DRAFT, "mock_execute", None, "safety.generate_rally_points", ["site_id", "home"], MISSION_SPEC_SCHEMA, [], ["不要上传 rally points 到飞控。"], ["Draft only."], STANDARD_FAILURE_SCHEMA, "plan_first_mock"),
    "safety.flight_risk": CanonicalTool("safety.flight_risk", "分析遥测风险和返航建议。", ["safety_agent"], PermissionLevel.L1_ANALYSIS, "mock_execute", None, "safety.detect_flight_risk"),
    "safety.emergency_procedure": CanonicalTool("safety.emergency_procedure", "返回异常事件处置建议。", ["safety_agent"], PermissionLevel.L1_ANALYSIS, "mock_execute", None, "safety.get_emergency_procedure"),
    "fleet.status": CanonicalTool("fleet.status", "读取机队、机场和无人机可用性。", ["mission_agent", "safety_agent"], PermissionLevel.L0_READ, "mock_execute", None, "fleet.get_fleet_status"),
    "fleet.dispatch": CanonicalTool("fleet.dispatch", "生成无人机/机场调度草案。", ["mission_agent"], PermissionLevel.L2_DRAFT, "mock_execute", None, "fleet.optimize_task_assignment"),
    "inspection.detect_defects": CanonicalTool("inspection.detect_defects", "运行巡检缺陷识别。", ["inspection_agent"], PermissionLevel.L1_ANALYSIS, "mock_execute", None, "media.run_defect_detection"),
    "report.generate": CanonicalTool("report.generate", "生成报告草稿。", ["report_agent"], PermissionLevel.L2_DRAFT, "mock_execute", None, "report.generate_report_draft"),
    "report.export": CanonicalTool("report.export", "导出报告，需要业务审批。", ["report_agent"], PermissionLevel.L3_BUSINESS_WRITE, "approval_required", None, "report.export_report"),
    "maps.weather": CanonicalTool("maps.weather", "查询天气和适飞环境。", ["safety_agent", "mission_agent"], PermissionLevel.L0_READ, "mock_execute", "Environment_Query_Weather", "maps.weather", ["location", "time"]),
    "maps.no_fly_zone": CanonicalTool("maps.no_fly_zone", "检查禁飞区或空域风险。", ["safety_agent", "mission_agent"], PermissionLevel.L1_ANALYSIS, "mock_execute", "Environment_Check_NoFlyZone", "safety.maps_check_no_fly_zone", ["location"]),
    "vehicle.state": CanonicalTool("vehicle.state", "读取无人机状态、电量、GPS、信号和遥测。", ["safety_agent", "command_agent", "mission_agent"], PermissionLevel.L0_READ, "mock_execute", "Query_Flight_Status", "drone.get_vehicle_state"),
    "vehicle.telemetry": CanonicalTool("vehicle.telemetry", "读取当前飞行遥测快照，用于监控和风险判断。", ["safety_agent"], PermissionLevel.L0_READ, "mock_execute", None, "drone.get_realtime_telemetry"),
    "payload.status": CanonicalTool("payload.status", "读取载荷状态，用于飞前检查。", ["safety_agent"], PermissionLevel.L0_READ, "mock_execute", None, "drone.get_payload_status"),
    "unknown": CanonicalTool("unknown", "未知或不支持意图。", ["command_agent"], PermissionLevel.L5_FORBIDDEN, "blocked", "Unknown", None),
}


NLU_INTENTS: dict[str, NluIntent] = {
    "Drone_Takeoff": NluIntent(
        "1001",
        "Drone_Takeoff",
        "起飞",
        "识别用户起飞意图。安全关键动作，仅能生成审批请求，不能直接执行。",
        "drone.takeoff",
        {"reason": "起飞原因或任务背景"},
        ["起飞", "升空", "飞起来"],
    ),
    "Drone_Land": NluIntent(
        "1002",
        "Drone_Land",
        "降落",
        "识别用户降落意图。安全关键动作，需要审批。",
        "drone.land",
        {"reason": "降落原因"},
        ["降落", "落地", "落下来"],
    ),
    "Drone_Hover": NluIntent(
        "1003",
        "Drone_Hover",
        "悬停",
        "识别悬停或停住意图。MVP 仅生成模拟动作。",
        "drone.hover",
        {"duration": "悬停时长"},
        ["悬停", "停住", "定住", "保持当前位置"],
    ),
    "Drone_Ascend": NluIntent(
        "1004",
        "Drone_Ascend",
        "上升",
        "识别上升或升高意图。MVP 仅生成模拟动作。",
        "drone.move",
        {"height": "上升高度"},
        ["上升", "升高", "抬高", "向上飞", "提高飞行高度", "高度提高", "升空"],
    ),
    "Drone_Descend": NluIntent(
        "1005",
        "Drone_Descend",
        "下降",
        "识别下降或降低意图。MVP 仅生成模拟动作。",
        "drone.move",
        {"height": "下降高度"},
        ["下降", "降低", "降一点", "向下飞", "高度降到", "下沉"],
    ),
    "Drone_Move": NluIntent(
        "1006",
        "Drone_Move",
        "移动",
        "识别前后左右移动意图。MVP 仅生成模拟动作。",
        "drone.move",
        {"direction": "移动方向", "distance": "移动距离"},
        ["前飞", "后飞", "左飞", "右飞", "向前", "向后", "向左", "向右", "前进", "后退", "左移", "右移", "移动"],
    ),
    "Drone_Turn": NluIntent(
        "1007",
        "Drone_Turn",
        "转向",
        "识别左转、右转或调头意图。MVP 仅生成模拟动作。",
        "drone.move",
        {"direction": "转向方向", "angle": "转向角度"},
        ["左转", "右转", "转向", "转到", "调整航向", "航向", "目标方向", "调头"],
    ),
    "Drone_Return_Home": NluIntent(
        "1008",
        "Drone_Return_Home",
        "返航",
        "识别返航意图。安全关键动作，需要人工审批。",
        "drone.return_home",
        {"reason": "返航原因"},
        ["返航", "回家", "回起飞点", "一键返航"],
    ),
    "Camera_Take_Photo": NluIntent(
        "2001",
        "Camera_Take_Photo",
        "拍照",
        "识别拍照或截图意图。MVP 仅读取载荷状态。",
        "camera.control",
        {},
        ["拍照", "拍一张", "截图", "拍摄", "抓拍", "保存当前图像", "保存当前图片", "热斑照片"],
    ),
    "Camera_Start_Record": NluIntent(
        "2002",
        "Camera_Start_Record",
        "开始录像",
        "识别开始录像意图。MVP 仅读取载荷状态。",
        "camera.control",
        {},
        ["开始录像", "录像", "开始录", "录制"],
    ),
    "Camera_Stop_Record": NluIntent(
        "2003",
        "Camera_Stop_Record",
        "停止录像",
        "识别停止录像意图。MVP 仅读取载荷状态。",
        "camera.control",
        {},
        ["停止录像", "结束录像", "录像结束", "停录", "停止录制", "停止当前视频录制", "结束录制", "退出录像模式", "关闭录像", "别录了"],
    ),
    "Gimbal_Control": NluIntent(
        "2004",
        "Gimbal_Control",
        "云台控制",
        "识别云台俯仰、偏航或横滚控制意图。MVP 仅读取载荷状态。",
        "camera.control",
        {"pitch": "俯仰角", "yaw": "偏航角", "roll": "横滚角"},
        ["云台", "俯仰", "偏航", "横滚"],
    ),
    "Camera_Zoom": NluIntent(
        "2005",
        "Camera_Zoom",
        "相机变焦",
        "识别相机变焦、拉近或拉远意图。MVP 仅读取载荷状态。",
        "camera.control",
        {"zoom_level": "变焦等级"},
        ["变焦", "拉近", "拉远", "放大", "缩小"],
    ),
    "Mission_Set_Route": NluIntent(
        "3001",
        "Mission_Set_Route",
        "设置航线",
        "识别创建任务、设置航线、航点或规划航线意图。",
        "mission.plan_route",
        {"site": "作业区域或站点", "altitude": "飞行高度", "mission_type": "任务类型"},
        ["设置航线", "设置航点", "设置A区航点", "规划航线", "航点任务", "巡检航点", "规划", "航线", "光伏巡检", "光伏板巡检", "生成QGC计划文件", "QGC计划", "QGC plan", "plan草案"],
    ),
    "Mission_Start_Cruise": NluIntent(
        "3002",
        "Mission_Start_Cruise",
        "开始巡航",
        "识别开始巡航或执行任务意图。涉及安全边界，需审批或模拟。",
        "mission.start_or_save",
        {"mission_id": "任务编号"},
        ["开始巡航", "开始自动巡航", "执行任务", "执行刚才的任务", "执行当前任务", "开始任务", "启动任务", "启动巡检任务", "启动A区巡检", "起飞巡航", "巡航任务"],
    ),
    "Mission_Save": NluIntent(
        "3003",
        "Mission_Save",
        "保存任务",
        "识别保存任务或保存航线意图。业务写入需要审批。",
        "mission.start_or_save",
        {},
        ["保存任务", "保存航线", "保存", "存一下"],
    ),
    "Query_Battery": NluIntent("4001", "Query_Battery", "查询电量", "识别查询电量意图。", "vehicle.state", {}, ["电量", "剩余电", "电池百分比", "多少电", "还有多少电", "电池余量", "电池"]),
    "Query_Signal": NluIntent("4002", "Query_Signal", "查询信号", "识别查询信号或图传质量意图。", "vehicle.state", {}, ["信号", "图传", "遥控链路", "链路质量", "通信链路", "链路"]),
    "Query_GPS": NluIntent("4003", "Query_GPS", "查询GPS", "识别查询 GPS、定位或卫星状态意图。", "vehicle.state", {}, ["gps", "GPS", "定位", "卫星"]),
    "Query_Altitude_Distance": NluIntent("4004", "Query_Altitude_Distance", "查询高度距离", "识别查询高度、距离、飞多高或飞多远意图。", "vehicle.state", {}, ["高度", "距离", "飞多高", "飞多远"]),
    "Query_Flight_Status": NluIntent("4005", "Query_Flight_Status", "查询飞行状态", "识别查询飞行状态或机体状态意图。", "vehicle.state", {}, ["状态", "飞行情况", "机体状态", "飞行中", "是否在飞"]),
    "Safety_Emergency_Stop": NluIntent(
        "5001",
        "Safety_Emergency_Stop",
        "紧急停机",
        "识别紧急停机或急停意图。极高风险，仅能进入安全审批链路。",
        "drone.emergency_stop",
        {},
        ["紧急停机", "急停", "立即停机", "紧急停止", "危险，停机", "危险停机", "立刻停止飞行", "停止飞行"],
    ),
    "Safety_Obstacle_Avoidance": NluIntent(
        "5002",
        "Safety_Obstacle_Avoidance",
        "避障设置",
        "识别避障或障碍相关设置意图。MVP 仅返回安全建议。",
        "safety.flight_risk",
        {},
        ["避障", "障碍"],
    ),
    "Environment_Query_Weather": NluIntent(
        "6001",
        "Environment_Query_Weather",
        "查询天气",
        "识别天气、风力或适飞条件查询意图。",
        "maps.weather",
        {"location": "位置", "time": "时间"},
        ["天气", "风力", "风大", "大风", "风速", "适飞", "能飞吗", "能不能飞", "适不适合飞"],
    ),
    "Environment_Check_NoFlyZone": NluIntent(
        "6002",
        "Environment_Check_NoFlyZone",
        "检查禁飞区",
        "识别禁飞区、限飞或空域检查意图。",
        "maps.no_fly_zone",
        {"location": "位置"},
        ["禁飞区", "限飞", "可飞区域", "空域"],
    ),
    "Unknown": NluIntent("9999", "Unknown", "未知", "无法识别或不支持的无人机地面站意图。", "unknown"),
}


def nlu_intents_for_canonical(canonical_name: str) -> list[NluIntent]:
    """Return NLU intents projected from one canonical tool."""

    return [intent for intent in NLU_INTENTS.values() if intent.canonical_tool == canonical_name]


def list_nlu_intents() -> list[dict[str, Any]]:
    """Return NLU intent records for UI/debugging."""

    return [intent.model_dump() for intent in NLU_INTENTS.values()]


def function_tool_schemas() -> list[dict[str, Any]]:
    """Return OpenAI-compatible NLU function-call schemas.

    These are intent classifiers, not executable backend tools.
    """

    return [intent.tool_schema() for intent in NLU_INTENTS.values()]


def local_intent_rules() -> dict[str, list[str]]:
    """Return deterministic recall rules keyed by NLU function name."""

    return {name: intent.keywords for name, intent in NLU_INTENTS.items() if intent.keywords}


def intent_to_function_map() -> dict[str, str]:
    """Return legacy intent-id to NLU function-name mapping."""

    return {intent.intent_id: intent.function_name for intent in NLU_INTENTS.values()}


def function_display_names() -> dict[str, str]:
    """Return NLU function-name to Chinese display-name mapping."""

    return {name: intent.display_name for name, intent in NLU_INTENTS.items()}


def display_name_to_intent_id() -> dict[str, str]:
    """Return Chinese display-name to legacy intent-id mapping."""

    return {intent.display_name: intent.intent_id for intent in NLU_INTENTS.values()}


def slot_schema() -> dict[str, list[str]]:
    """Return legacy slot names keyed by NLU function name."""

    return {name: list(intent.slots) for name, intent in NLU_INTENTS.items() if intent.slots}


_FUNCTION_BY_NAME = {tool["function"]["name"]: tool for tool in function_tool_schemas()}


def list_canonical_tools() -> list[dict[str, Any]]:
    """Return all canonical tool records."""

    return [tool.model_dump() for tool in CANONICAL_TOOLS.values()]


def canonical_tools_for_agent(agent_group: str) -> list[CanonicalTool]:
    """Return canonical tools visible to one compressed agent group."""

    static_tools = [tool for tool in CANONICAL_TOOLS.values() if agent_group in tool.agent_groups]
    return [*static_tools, *_extended_catalog_tools_for_agent(agent_group)]


def _extended_catalog_tools_for_agent(agent_group: str) -> list[CanonicalTool]:
    """Expose large MCP tool families through route-scoped agent manifests.

    English: the expanded ~200-tool catalog is intentionally projected by
    category, so each specialist sees only relevant tools. These entries are
    stub/mock adapter contracts, not real drone control.
    中文：扩展工具目录按类别渐进披露给不同 Agent，避免所有工具一次性塞给
    LLM；这些工具只是 stub/mock 能力契约，不会绕过安全边界。
    """

    category_agents: dict[str, list[str]] = {
        "perception": ["inspection_agent", "safety_agent"],
        "tracking": ["safety_agent", "mission_agent"],
        "planning": ["mission_agent", "safety_agent"],
        "mapping": ["mission_agent", "inspection_agent"],
        "navigation": ["safety_agent", "mission_agent"],
        "payload": ["safety_agent", "inspection_agent", "command_agent"],
        "operations": ["mission_agent", "report_agent", "safety_agent"],
        "diagnostics": ["safety_agent", "report_agent"],
        "logs": ["report_agent", "safety_agent"],
    }
    tools: list[CanonicalTool] = []
    for descriptor in TOOL_DESCRIPTORS.values():
        agent_groups = category_agents.get(descriptor.category)
        if not agent_groups or agent_group not in agent_groups:
            continue
        canonical_name = f"mcp.{descriptor.name}"
        if canonical_name in CANONICAL_TOOLS:
            continue
        if any(tool.mcp_tool == descriptor.name for tool in CANONICAL_TOOLS.values()):
            continue
        execution_mode: ExecutionMode = "approval_required" if descriptor.permission_level in {PermissionLevel.L3_BUSINESS_WRITE, PermissionLevel.L4_SAFETY_CRITICAL} else "mock_execute"
        if descriptor.permission_level == PermissionLevel.L5_FORBIDDEN:
            execution_mode = "blocked"
        tools.append(
            CanonicalTool(
                canonical_name,
                descriptor.description,
                agent_groups,
                descriptor.permission_level,
                execution_mode,
                None,
                descriptor.name,
                [],
                {},
                [],
                [],
                ["Expanded catalog entry; use through MCPGateway only."],
                STANDARD_FAILURE_SCHEMA,
                "stub_or_future_adapter",
            )
        )
    return tools


def function_to_mcp_mapping() -> dict[str, str]:
    """Return function-name to MCP-tool mapping derived from the canonical table."""

    mapping = {tool.function_tool: tool.mcp_tool for tool in CANONICAL_TOOLS.values() if tool.function_tool and tool.mcp_tool}
    for intent in NLU_INTENTS.values():
        canonical = CANONICAL_TOOLS.get(intent.canonical_tool or "")
        if canonical and canonical.mcp_tool:
            mapping[intent.function_name] = canonical.mcp_tool
    return mapping


def function_tools_for_agent(agent_group: str) -> list[dict[str, Any]]:
    """Return OpenAI-compatible function schemas for one agent group."""

    canonical_names = {tool.name for tool in canonical_tools_for_agent(agent_group)}
    names: list[str] = []
    for intent in NLU_INTENTS.values():
        if intent.canonical_tool in canonical_names:
            names.append(intent.function_name)
    return [_FUNCTION_BY_NAME[name] for name in dict.fromkeys(names) if name in _FUNCTION_BY_NAME]


def mcp_tools_for_agent(agent_group: str) -> list[dict[str, str]]:
    """Return MCP descriptors for one agent group."""

    names = [tool.mcp_tool for tool in canonical_tools_for_agent(agent_group) if tool.mcp_tool]
    descriptors: list[dict[str, str]] = []
    for name in dict.fromkeys(names):
        descriptor = TOOL_DESCRIPTORS.get(name)
        if descriptor is None:
            continue
        descriptors.append(
            {
                "name": descriptor.name,
                "permission_level": descriptor.permission_level.value,
                "description": descriptor.description,
                "category": descriptor.category,
                "implementation_status": descriptor.implementation_status,
            }
        )
    return descriptors
