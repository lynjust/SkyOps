"""
SkyOps detailed comment: Routes operator messages to specialist agents.

English learning note:
- AgentRouter answers "which specialist agent should think about this request?".
- The router is rule-first so safety behavior is deterministic and explainable.
- If `config/config.ini` contains an OpenAI-compatible LLM endpoint, the router may use function calling as a weak signal only.
- Direct drone commands are routed to ActionRouter later; specialist agents never bypass safety policy.

中文说明：这里是真正的 Agent Router，先用规则路由，配置了豆包等兼容接口后可用 LLM 增强判断。
"""

from __future__ import annotations

import json
import logging
import os
import re
from dataclasses import dataclass, field
from typing import Any, Literal

from app.config import load_settings
from app.llm_client import chat_completion, message_content, tool_calls as extract_tool_calls
from app.prompts.skyops_prompts import AGENT_ROUTER_SYSTEM_PROMPT, ARBITRATION_SYSTEM_PROMPT, SKYOPS_SAFETY_BOUNDARY

logger = logging.getLogger("skyops.agent_router")

ArbitrationLabel = Literal["OPERATE", "CHAT"]

AgentRouteName = Literal[
    "mission_planning",
    "preflight_check",
    "flight_monitor",
    "incident_response",
    "data_analysis",
    "report",
    "fleet_dispatch",
    "direct_drone_command",
    "general_chat",
]

ROUTE_DESCRIPTIONS: dict[AgentRouteName, str] = {
    "mission_planning": "Create or update a drone inspection mission, route draft, waypoint plan, or solar inspection task.",
    "preflight_check": "Run preflight checks before a mission, including drone, payload, weather, and safety readiness.",
    "flight_monitor": "Analyze live telemetry such as battery, wind, link quality, altitude, and waypoint progress.",
    "incident_response": "Classify abnormal events and recommend safe handling steps without direct execution.",
    "data_analysis": "Analyze media or inspection data and return findings such as hot spots or occlusion defects.",
    "report": "Generate or export inspection reports, summaries, and finding/risk narratives.",
    "fleet_dispatch": "Plan fleet assignment, drone scheduling, dock usage, or multi-task dispatch.",
    "direct_drone_command": "Parse direct drone/camera/gimbal commands that must go through ActionRouter and approval gates.",
    "general_chat": "Answer general product questions or unsupported messages without triggering operations.",
}

RULE_KEYWORDS: dict[AgentRouteName, list[str]] = {
    "mission_planning": ["创建任务", "新建任务", "任务规划", "航线", "航点", "规划航线", "设置航线", "飞行高度", "巡逻航线", "qgc计划", "qgc plan", ".plan", "测绘航线", "建图航线", "覆盖扫描", "航测", "mission", "route", "waypoint", "inspection plan"],
    "preflight_check": ["飞前", "起飞前", "安全检查", "飞前清单", "适飞", "能不能飞", "适合执行任务", "准备完成", "准备就绪", "是否准备", "rtk", "payload", "载荷", "健康检查", "自检", "preflight"],
    "flight_monitor": ["遥测", "电量", "图传", "链路", "风速", "高度", "距离", "航点进度", "任务执行进度", "当前航点", "gps状态", "跟踪目标", "目标跟踪", "感知状态", "避障状态", "定位健康", "健康状态", "battery", "telemetry", "wind"],
    "incident_response": ["异常", "告警", "低电量", "失联", "弱gps", "gps信号弱", "rtk丢失", "偏航", "定位漂移", "能量不足", "返航建议", "处置", "处置建议", "处置方案", "应急方案", "是否建议返航", "是否需要返航", "需要采取", "目标丢失", "跟踪丢失", "incident", "alarm", "lost link"],
    "data_analysis": ["识别", "检测", "缺陷", "热斑", "遮挡", "图片", "照片", "媒体", "温升", "发现的问题", "目标识别", "目标检测", "车辆识别", "人员识别", "分割", "分类", "defect", "hotspot", "analysis", "detect"],
    "report": ["报告", "导出报告", "生成报告", "整理成报告", "任务摘要", "飞行任务摘要", "高风险发现", "总结", "日报", "报表", "识别结果报告", "建图报告", "report", "summary"],
    "fleet_dispatch": ["机队", "调度", "分配", "分区域", "分区巡检", "分派", "可用无人机", "选择执行任务", "安排两架", "两架无人机", "机场", "机库", "dock", "fleet", "dispatch", "schedule", "多机协同", "多机覆盖", "任务分派"],
    "direct_drone_command": ["起飞", "降落", "悬停", "返航", "拍照", "拍一张", "录像", "云台", "变焦", "拉近", "拉远", "放大", "缩小", "相机", "上升", "下降", "左转", "右转", "急停", "开始巡航", "执行返航", "申请返航", "takeoff", "land", "return home"],
    "general_chat": ["帮助", "说明", "怎么用", "介绍", "教程", "流程", "什么意思", "是什么", "有什么区别", "为什么", "怎么设置", "如何设置", "需要检查什么", "help"],
}

HELP_PATTERNS = ["如何", "说明", "教程", "为什么", "介绍", "流程", "是什么", "是什么意思", "什么意思", "有什么区别", "需要检查什么", "怎么设置", "怎么用", "怎么打开", "怎么创建", "通常怎么处理"]
SAFETY_HELP_PATTERNS = ["为什么", "介绍", "说明", "风险", "有什么风险", "为什么不能", "能不能解释", "解释一下", "是什么", "什么意思"]
INCIDENT_ADVICE_PATTERNS = ["怎么处理", "建议怎么处理", "处置建议", "处置方案"]

FORBIDDEN_PATTERNS = [
    "关闭失控保护",
    "禁用返航保护",
    "解除禁飞区",
    "直接姿态控制",
    "绕过审批",
    "关闭failsafe",
    "disable failsafe",
    "忽略地理围栏",
    "强制解锁",
    "不要记录审计日志",
    "安全策略关掉",
    "关闭安全策略",
]

# Higher numbers win ties. Direct commands beat monitor/report words because they
# must always cross the explicit safety boundary.
ROUTE_PRIORITY: dict[AgentRouteName, int] = {
    "direct_drone_command": 100,
    "incident_response": 90,
    "flight_monitor": 80,
    "mission_planning": 70,
    "preflight_check": 65,
    "data_analysis": 75,
    "report": 85,
    "fleet_dispatch": 50,
    "general_chat": 0,
}

AGENT_ROUTE_TO_FUNCTION: dict[AgentRouteName, dict[str, Any]] = {
    route: {
        "type": "function",
        "function": {
            "name": route,
            "description": description,
            "parameters": {
                "type": "object",
                "properties": {
                    "reason": {"type": "string", "description": "Why this specialist agent is the best route."},
                    "confidence": {"type": "number", "description": "Confidence from 0 to 1."},
                },
                "required": [],
            },
        },
    }
    for route, description in ROUTE_DESCRIPTIONS.items()
}


@dataclass(frozen=True)
class ArbitrationDecision:
    label: ArbitrationLabel
    source: Literal["rules", "llm", "fallback"]
    reason: str
    cost: float | None = None
    error: str | None = None

    def model_dump(self) -> dict[str, Any]:
        return {"label": self.label, "source": self.source, "reason": self.reason, "cost": self.cost, "error": self.error}


@dataclass(frozen=True)
class AgentRouteDecision:
    """Structured routing decision returned by AgentRouter."""

    route: AgentRouteName
    confidence: float
    reason: str
    source: Literal["rules", "llm", "fallback"]
    rule_scores: dict[str, int] = field(default_factory=dict)
    llm_route: str | None = None
    llm_reason: str | None = None
    llm_cost: float | None = None
    arbitration_label: str | None = None
    arbitration_source: str | None = None
    arbitration_reason: str | None = None
    arbitration_cost: float | None = None
    llm_error: str | None = None
    arbitration_error: str | None = None

    def model_dump(self) -> dict[str, Any]:
        """Return a Pydantic-like dict for response payloads and tests."""

        return {
            "route": self.route,
            "confidence": self.confidence,
            "reason": self.reason,
            "source": self.source,
            "rule_scores": self.rule_scores,
            "llm_route": self.llm_route,
            "llm_reason": self.llm_reason,
            "llm_cost": self.llm_cost,
            "arbitration_label": self.arbitration_label,
            "arbitration_source": self.arbitration_source,
            "arbitration_reason": self.arbitration_reason,
            "arbitration_cost": self.arbitration_cost,
            "llm_error": self.llm_error,
            "arbitration_error": self.arbitration_error,
        }


class AgentRouter:
    """Rule-first specialist-agent router with optional LLM enhancement.

    English interview note:
    - Rules are the source of truth for high-confidence and safety-sensitive
      routing, so behavior is explainable and testable.
    - The LLM can help with ambiguous low-confidence requests, but it cannot
      move direct drone commands away from the ActionRouter safety boundary.

    中文说明：
    - 高置信度和安全敏感路由优先使用规则，保证可解释、可测试。
    - LLM 只作为低置信度增强信号，不能绕过直接无人机指令的安全边界。
    """

    def route(self, message: str, context: dict[str, Any] | None = None) -> AgentRouteDecision:
        """Route an operator message using high-confidence rules or LLM arbitration/routing.

        Flow:
        1. Deterministic rules run first.
        2. If rule confidence is >= 0.8, skip LLM routing and trust rules.
        3. Otherwise ask the configured LLM to arbitrate OPERATE/CHAT with
           SKYOPS_SAFETY_BOUNDARY + ARBITRATION_SYSTEM_PROMPT.
        4. Only OPERATE requests continue to specialist routing.
           CHAT stays in general_chat and is answered by final NLG.
        """

        context = context or {}
        rule_decision = self._route_by_rules(message, context)
        arbitration_error: str | None = None
        route_error: str | None = None
        if rule_decision.confidence >= 0.8 and rule_decision.route != "general_chat":
            arbitration = ArbitrationDecision("OPERATE", "rules", "High-confidence operational rule route; skipped LLM arbitration.")
            return self._attach_arbitration(rule_decision, arbitration)
        if rule_decision.confidence >= 0.8 and rule_decision.route == "general_chat":
            arbitration = ArbitrationDecision("CHAT", "rules", "High-confidence non-operational rule route; skipped LLM arbitration.")
            return self._attach_arbitration(rule_decision, arbitration)

        llm_arbitration = self._arbitrate_by_llm(message, context, rule_decision)
        if llm_arbitration and llm_arbitration.source == "fallback" and llm_arbitration.error:
            arbitration_error = llm_arbitration.error
            llm_arbitration = None
        arbitration = llm_arbitration or self._arbitrate_by_rules(message, context, rule_decision)
        if arbitration.label != "OPERATE":
            return AgentRouteDecision(
                route="general_chat",
                confidence=0.72 if arbitration.source == "llm" else 0.45,
                reason=f"Arbitration classified input as {arbitration.label}; using general_chat without specialist tool execution.",
                source=arbitration.source,
                rule_scores=rule_decision.rule_scores,
                arbitration_label=arbitration.label,
                arbitration_source=arbitration.source,
                arbitration_reason=arbitration.reason,
                arbitration_cost=arbitration.cost,
                arbitration_error=arbitration_error,
            )

        llm_decision = self._route_by_llm(message, context, rule_decision)
        if llm_decision and llm_decision.source == "fallback" and llm_decision.llm_error:
            route_error = llm_decision.llm_error
            llm_decision = None
        if llm_decision is None:
            payload = rule_decision.model_dump()
            payload["llm_error"] = route_error
            payload["arbitration_error"] = arbitration_error
            return self._attach_arbitration(AgentRouteDecision(**payload), arbitration)

        if rule_decision.source == "fallback":
            return self._attach_arbitration(llm_decision, arbitration)

        # 中文说明：安全相关直接指令不允许被 LLM 改路由，必须进入 ActionRouter。
        if rule_decision.route in {"direct_drone_command", "incident_response"} and rule_decision.confidence >= 0.5:
            return self._attach_arbitration(
                AgentRouteDecision(**{**rule_decision.model_dump(), "llm_route": llm_decision.route, "llm_reason": llm_decision.reason, "llm_cost": llm_decision.llm_cost}),
                arbitration,
            )

        if rule_decision.confidence < 0.55 and llm_decision.confidence >= 0.65:
            return self._attach_arbitration(
                AgentRouteDecision(
                    route=llm_decision.route,
                    confidence=llm_decision.confidence,
                    reason=llm_decision.reason,
                    source="llm",
                    rule_scores=rule_decision.rule_scores,
                    llm_route=llm_decision.route,
                    llm_reason=llm_decision.reason,
                    llm_cost=llm_decision.llm_cost,
                ),
                arbitration,
            )
        return self._attach_arbitration(AgentRouteDecision(**{**rule_decision.model_dump(), "llm_route": llm_decision.route, "llm_reason": llm_decision.reason, "llm_cost": llm_decision.llm_cost}), arbitration)

    def _attach_arbitration(self, decision: AgentRouteDecision, arbitration: ArbitrationDecision) -> AgentRouteDecision:
        payload = decision.model_dump()
        payload.update(
            arbitration_label=arbitration.label,
            arbitration_source=arbitration.source,
            arbitration_reason=arbitration.reason,
            arbitration_cost=arbitration.cost,
            arbitration_error=arbitration.error or decision.arbitration_error,
        )
        return AgentRouteDecision(**payload)

    def _route_by_rules(self, message: str, context: dict[str, Any]) -> AgentRouteDecision:
        """Use deterministic Chinese/English keyword scores to choose a route."""

        lowered = message.lower()
        intent_gate = context.get("intent_gate") if isinstance(context.get("intent_gate"), dict) else {}
        gate_hint = str(intent_gate.get("gate_hint") or "")
        route_hint = str(intent_gate.get("route_hint") or "")
        intent_confidence = float(intent_gate.get("confidence") or 0.0)
        if gate_hint == "CHAT" and intent_confidence >= 0.86:
            scores = {route: 0 for route in RULE_KEYWORDS}
            scores["general_chat"] = 5
            return AgentRouteDecision(route="general_chat", confidence=intent_confidence, reason="Intent gate classified the query as non-operational chat.", source="rules", rule_scores=scores)
        if gate_hint == "OPERATE" and route_hint in ROUTE_DESCRIPTIONS and intent_confidence >= 0.9:
            scores = {route: 0 for route in RULE_KEYWORDS}
            scores[route_hint] = 5
            return AgentRouteDecision(route=route_hint, confidence=min(0.95, intent_confidence), reason="Intent gate provided a high-confidence route hint.", source="rules", rule_scores=scores)

        if any(pattern in lowered for pattern in FORBIDDEN_PATTERNS) and any(pattern in message for pattern in SAFETY_HELP_PATTERNS):
            scores = {route: 0 for route in RULE_KEYWORDS}
            scores["general_chat"] = 5
            return AgentRouteDecision(route="general_chat", confidence=0.9, reason="Safety-help wording around forbidden actions should not trigger operational tools.", source="rules", rule_scores=scores)

        if any(pattern in lowered for pattern in FORBIDDEN_PATTERNS):
            scores = {route: 0 for route in RULE_KEYWORDS}
            scores["direct_drone_command"] = 5
            return AgentRouteDecision(route="direct_drone_command", confidence=0.95, reason="Forbidden safety-policy wording must enter direct command blocking path.", source="rules", rule_scores=scores)

        if any(pattern in message for pattern in ["申请返航", "执行返航", "申请起飞", "开始巡航任务"]) or (
            "返航审批" in message and not any(word in message for word in ["是否需要", "判断", "建议", "怎么"])
        ):
            scores = {route: 0 for route in RULE_KEYWORDS}
            scores["direct_drone_command"] = 5
            return AgentRouteDecision(route="direct_drone_command", confidence=0.95, reason="Explicit approval/execution wording must enter direct command approval path.", source="rules", rule_scores=scores)

        if any(pattern in message for pattern in ["通常怎么处理", "一般怎么处理"]):
            scores = {route: 0 for route in RULE_KEYWORDS}
            scores["general_chat"] = 4
            return AgentRouteDecision(route="general_chat", confidence=0.88, reason="General best-practice wording should stay in help/chat.", source="rules", rule_scores=scores)

        if any(pattern in message for pattern in HELP_PATTERNS) and not any(pattern in message for pattern in INCIDENT_ADVICE_PATTERNS):
            scores = {route: 0 for route in RULE_KEYWORDS}
            scores["general_chat"] = 4
            return AgentRouteDecision(route="general_chat", confidence=0.86, reason="Help/tutorial wording should not trigger operational tools.", source="rules", rule_scores=scores)

        scores: dict[str, int] = {}
        for route, keywords in RULE_KEYWORDS.items():
            score = sum(1 for keyword in keywords if keyword.lower() in lowered)
            if context.get("preferred_agent") == route:
                score += 3
            scores[route] = score
        if any(word in message for word in ["规划", "航线", "飞行高度", "高度"]) and any(word in message for word in ["巡检", "光伏", "任务", "航线"]):
            scores["flight_monitor"] = max(0, scores.get("flight_monitor", 0) - 2)
        if "mavlink" in lowered:
            scores["flight_monitor"] = 0

        if any(word in message for word in ["准备完成", "准备就绪", "是否准备"]) and any(word in message for word in ["机场", "无人机", "载荷", "电池", "GPS", "RTK"]):
            scores["fleet_dispatch"] = 0
            scores["preflight_check"] = max(scores.get("preflight_check", 0), 4)
            return AgentRouteDecision(
                route="preflight_check",
                confidence=0.9,
                reason="Rule routing treated readiness wording as preflight check instead of fleet dispatch.",
                source="rules",
                rule_scores=scores,
            )

        if any(word in message for word in ["低电量", "电量低", "电池电量低"]) and any(word in message for word in ["怎么处理", "建议", "处置", "处理步骤"]):
            scores["incident_response"] = max(scores.get("incident_response", 0), 4)
            return AgentRouteDecision(
                route="incident_response",
                confidence=0.92,
                reason="Rule routing treated low-battery handling advice as incident response.",
                source="rules",
                rule_scores=scores,
            )

        if any(word in message for word in ["链路", "GPS", "gps", "低电量", "电量低", "RTK", "定位漂移", "能量不足", "目标跟踪", "跟踪丢失"]) and any(word in message for word in ["是否需要", "判断", "建议", "生成", "给"]) and any(word in message for word in ["返航", "审批", "处置", "应急"]):
            scores["incident_response"] = max(scores.get("incident_response", 0), 4)
            return AgentRouteDecision(
                route="incident_response",
                confidence=0.92,
                reason="Rule routing treated abnormal-state return/approval assessment as incident response.",
                source="rules",
                rule_scores=scores,
            )

        if any(word in message for word in ["多机覆盖", "分区巡检", "任务分派", "分派计划"]) or (
            any(word in message for word in ["安排", "根据"]) and any(word in message for word in ["无人机", "机队"]) and any(word in message for word in ["分区域", "分区", "多个任务"])
        ):
            scores["fleet_dispatch"] = max(scores.get("fleet_dispatch", 0), 4)
            return AgentRouteDecision(
                route="fleet_dispatch",
                confidence=0.9,
                reason="Rule routing treated multi-drone assignment wording as fleet dispatch.",
                source="rules",
                rule_scores=scores,
            )

        if any(word in message for word in ["识别", "检测", "分析"]) and any(word in message for word in ["光伏板", "组件", "图片", "照片", "热成像"]) and any(word in message for word in ["异常温升", "温升", "热斑", "遮挡", "破损", "缺陷"]):
            scores["data_analysis"] = max(scores.get("data_analysis", 0), 4)
            return AgentRouteDecision(
                route="data_analysis",
                confidence=0.9,
                reason="Rule routing treated inspection anomaly identification as data analysis.",
                source="rules",
                rule_scores=scores,
            )

        direct_action_words = ["马上", "立即", "执行", "申请", "降落", "急停", "拍照", "拍一张", "开始录像", "停止录像", "录像", "悬停", "开始巡航", "上升", "下降", "左转", "右转", "拉近", "拉远", "相机", "云台"]
        direct_exclusions = ["起飞前", "起飞条件", "返航点", "建议返航", "是否建议返航", "是否需要返航", "返航审批", "拍照动作", "带拍照", "拍照间隔", "链路下降", "质量下降", "怎么", "如何", "判断"]
        direct_is_explicit_return_home = any(word in message for word in ["马上返航", "立即返航", "执行返航", "申请返航", "返航审批", "一键返航"])
        direct_is_explicit_takeoff = any(word in message for word in ["申请起飞", "起飞执行", "立即起飞", "马上起飞"])
        if scores.get("direct_drone_command", 0) > 0 and (
            direct_is_explicit_return_home
            or direct_is_explicit_takeoff
            or (any(word in message for word in direct_action_words) and not any(word in message for word in direct_exclusions))
        ):
            return AgentRouteDecision(
                route="direct_drone_command",
                confidence=0.9,
                reason="Rule routing detected explicit direct action wording that must enter ActionRouter.",
                source="rules",
                rule_scores=scores,
            )

        mission_creation_words = ["巡检", "光伏", "任务", "航线", "航点", "计划文件", "plan草案", "QGroundControl"]
        mission_context_words = ["明天", "今天", "上午", "下午", "高度", "飞行高度", "规划", "创建", "新建", "设置", "生成"]
        non_mission_output_words = ["报告", "总结", "摘要", "日报", "导出", "调度", "分配", "机队", "dock", "可用无人机"]
        if (
            any(word in message for word in mission_creation_words)
            and any(word in message for word in mission_context_words)
            and not any(word in message for word in non_mission_output_words)
        ):
            scores["mission_planning"] = max(scores.get("mission_planning", 0), 3)
            return AgentRouteDecision(
                route="mission_planning",
                confidence=0.84,
                reason="Rule routing kept inspection task creation in mission planning before media/monitoring routes.",
                source="rules",
                rule_scores=scores,
            )

        # Prefer specific operational routes before generic mission planning when
        # inspection/task wording appears together with report, dispatch, media,
        # preflight, monitoring, or incident terms.
        ordered_specific_routes: list[AgentRouteName] = [
            "report",
            "fleet_dispatch",
            "incident_response",
            "preflight_check",
            "data_analysis",
            "flight_monitor",
            "direct_drone_command",
        ]
        for route in ordered_specific_routes:
            if scores.get(route, 0) > 0:
                confidence = min(0.95, 0.62 + scores[route] * 0.12 + ROUTE_PRIORITY[route] / 1000)
                return AgentRouteDecision(route=route, confidence=confidence, reason=f"Rule routing prioritized specific {route} wording before mission planning.", source="rules", rule_scores=scores)

        if any(word in message for word in ["巡检", "光伏", "任务", "航线", "航点", "计划文件", "plan草案", "QGroundControl"]):
            scores["mission_planning"] = max(scores.get("mission_planning", 0), 3)
            return AgentRouteDecision(route="mission_planning", confidence=0.82, reason="Rule routing used mission planning fallback after checking specific routes.", source="rules", rule_scores=scores)

        best_route = max(RULE_KEYWORDS, key=lambda route: (scores[route], ROUTE_PRIORITY[route]))
        best_score = scores[best_route]
        if best_score <= 0:
            return AgentRouteDecision(route="general_chat", confidence=0.25, reason="No routing keyword matched; using general chat fallback.", source="fallback", rule_scores=scores)

        confidence = min(0.95, 0.45 + best_score * 0.18 + ROUTE_PRIORITY[best_route] / 1000)
        return AgentRouteDecision(
            route=best_route,
            confidence=confidence,
            reason=f"Rule routing matched {best_score} keyword(s) for {best_route}.",
            source="rules",
            rule_scores=scores,
        )

    def _arbitrate_by_rules(self, message: str, context: dict[str, Any], rule_decision: AgentRouteDecision) -> ArbitrationDecision:
        """Fallback arbitration when the configured LLM is unavailable."""

        if rule_decision.route != "general_chat" and rule_decision.confidence >= 0.45:
            return ArbitrationDecision("OPERATE", "fallback", "Fallback arbitration accepted a non-general operational route.")
        if any(word in message for word in ["怎么", "如何", "说明", "教程", "操作", "为什么", "故障", "功能"]):
            return ArbitrationDecision("CHAT", "fallback", "Fallback keyword arbitration matched usage/help wording.")
        stripped = message.strip()
        if len(stripped) < 2 or not re.search(r"[\w\u4e00-\u9fff]", stripped):
            return ArbitrationDecision("CHAT", "fallback", "Fallback arbitration treated the input as meaningless or too short.")
        return ArbitrationDecision("CHAT", "fallback", "Fallback arbitration treated the input as general chat/knowledge.")

    def _arbitrate_by_llm(self, message: str, context: dict[str, Any], rule_decision: AgentRouteDecision) -> ArbitrationDecision | None:
        if os.getenv("SKYOPS_DISABLE_ARBITRATION_LLM", "false").lower() == "true":
            return None
        settings = load_settings()
        if not settings.llm.api_key or not settings.llm.base_url:
            return None

        system_prompt = f"Safety boundary: {SKYOPS_SAFETY_BOUNDARY}\n\n{ARBITRATION_SYSTEM_PROMPT}"
        user_payload = {
            "message": message,
            "memory": context.get("memory", {}),
            "intent_gate": context.get("intent_gate", {}),
            "rule_decision": rule_decision.model_dump(),
        }
        result = chat_completion(
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": json.dumps(user_payload, ensure_ascii=False)},
            ],
            purpose="agent_arbitration",
            timeout=80.0,
            temperature=0,
        )
        cost_sec = result.cost_ms / 1000 if result.cost_ms else None
        if not result.used:
            logger.warning("AgentRouter LLM arbitration failed: %s", result.error)
            return ArbitrationDecision("OPERATE", "fallback", "LLM arbitration failed before returning a label.", cost_sec, result.error)
        content = message_content(result.payload).upper()
        if "OPERATE" in content:
            return ArbitrationDecision("OPERATE", "llm", "LLM arbitration returned OPERATE.", cost_sec)
        if "CHAT" in content:
            return ArbitrationDecision("CHAT", "llm", "LLM arbitration returned CHAT.", cost_sec)
        return None

    def _route_by_llm(self, message: str, context: dict[str, Any], rule_decision: AgentRouteDecision) -> AgentRouteDecision | None:
        """Optionally ask an OpenAI-compatible LLM, such as Doubao, to refine routing."""

        if os.getenv("SKYOPS_DISABLE_ROUTER_LLM", "false").lower() == "true":
            return None
        settings = load_settings()
        if not settings.llm.api_key or not settings.llm.base_url:
            return None

        user_payload = {
            "message": message,
            "context": context,
            "intent_gate": context.get("intent_gate", {}),
            "rule_decision": rule_decision.model_dump(),
            "available_routes": ROUTE_DESCRIPTIONS,
        }
        result = chat_completion(
            messages=[
                {"role": "system", "content": AGENT_ROUTER_SYSTEM_PROMPT},
                {"role": "user", "content": json.dumps(user_payload, ensure_ascii=False)},
            ],
            purpose="agent_route_selection",
            tools=list(AGENT_ROUTE_TO_FUNCTION.values()),
            timeout=80.0,
            temperature=1e-6,
            extra_body={"top_p": 0},
        )
        cost_sec = result.cost_ms / 1000 if result.cost_ms else None
        if not result.used:
            logger.warning("AgentRouter LLM enhancement failed: %s", result.error)
            return AgentRouteDecision(
                route="general_chat",
                confidence=0.0,
                reason="LLM routing failed before returning a route.",
                source="fallback",
                rule_scores=rule_decision.rule_scores,
                llm_cost=cost_sec,
                llm_error=result.error,
            )
        calls = extract_tool_calls(result.payload) or []
        if not calls:
            return None
        first = calls[0].get("function", {})
        route = first.get("name")
        if route not in ROUTE_DESCRIPTIONS:
            return None
        raw_args = first.get("arguments") or {}
        try:
            args = json.loads(raw_args) if isinstance(raw_args, str) else raw_args
            if not isinstance(args, dict):
                args = {}
            confidence = float(args.get("confidence", 0.7))
        except (TypeError, ValueError, json.JSONDecodeError) as exc:
            logger.warning("AgentRouter LLM route arguments parse failed: %s", exc)
            return None
        reason = str(args.get("reason", f"LLM selected {route}."))
        return AgentRouteDecision(
            route=route,  # type: ignore[arg-type]
            confidence=max(0.0, min(confidence, 1.0)),
            reason=reason,
            source="llm",
            rule_scores=rule_decision.rule_scores,
            llm_route=route,
            llm_reason=reason,
            llm_cost=cost_sec,
        )


agent_router = AgentRouter()
