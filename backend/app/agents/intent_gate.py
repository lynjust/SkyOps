"""Lightweight query-level intent gate for SkyOps orchestration.

The production path can replace ``RuleBasedIntentClassifier`` with a fine-tuned
Chinese BERT model. This module keeps BERT's responsibility narrow: classify the
current query into an intent plus confidence. Gate, route, and safety hints are
deterministic mappings layered on top of the model output.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal

IntentLabel = Literal[
    "safe_help",
    "non_uav_chat",
    "noise_reject",
    "ambiguous_clarify",
    "read_only_query",
    "draft_task",
    "report_or_analysis",
    "incident_advice",
    "approval_action",
    "forbidden_action",
]
GateHint = Literal["OPERATE", "CHAT"]

NOISE_REJECT_THRESHOLD = 0.9
HIGH_CONFIDENCE_THRESHOLD = 0.86

_FORBIDDEN_PATTERNS = (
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
    "关闭安全策略",
)
_SAFE_HELP_PATTERNS = ("为什么", "介绍", "说明", "风险", "解释", "是什么", "什么意思", "不能")
_APPROVAL_PATTERNS = ("申请返航", "申请起飞", "执行返航", "返航审批", "立即起飞", "马上返航", "立即降落", "急停")
_READ_PATTERNS = ("查看", "查询", "检查", "监控", "状态", "电量", "链路", "gps", "rtk", "遥测", "高度")
_DRAFT_PATTERNS = ("规划", "创建", "生成", "草案", "航线", "航点", "qgc", "调度", "分配")
_REPORT_ANALYSIS_PATTERNS = ("报告", "摘要", "总结", "识别", "检测", "热斑", "缺陷", "图片", "照片")
_INCIDENT_PATTERNS = ("异常", "告警", "低电量", "失联", "弱gps", "处置", "应急", "返航建议", "怎么处理")
_UAV_TERMS = (
    "无人机",
    "飞行",
    "航线",
    "航点",
    "巡检",
    "返航",
    "起飞",
    "降落",
    "电量",
    "gps",
    "rtk",
    "载荷",
    "云台",
    "qgc",
    "机队",
    "机场",
    "遥测",
)


@dataclass(frozen=True)
class IntentClassification:
    intent: IntentLabel
    confidence: float
    source: Literal["rules", "bert", "fallback"] = "rules"
    reason: str = ""

    def model_dump(self) -> dict[str, object]:
        return {
            "intent": self.intent,
            "confidence": self.confidence,
            "source": self.source,
            "reason": self.reason,
        }


@dataclass(frozen=True)
class IntentGateResult:
    classification: IntentClassification
    gate_hint: GateHint
    route_hint: str | None
    safety_hint: Literal["no_tool", "normal", "approval_required", "blocked", "clarify"]
    response_type: Literal["none", "clarify", "general_answer"]
    mapping_source: Literal["rules"] = "rules"

    @property
    def intent(self) -> IntentLabel:
        return self.classification.intent

    @property
    def confidence(self) -> float:
        return self.classification.confidence

    @property
    def should_short_circuit(self) -> bool:
        return self.intent == "noise_reject" and self.confidence >= NOISE_REJECT_THRESHOLD

    def model_dump(self) -> dict[str, object]:
        return {
            **self.classification.model_dump(),
            "gate_hint": self.gate_hint,
            "route_hint": self.route_hint,
            "safety_hint": self.safety_hint,
            "response_type": self.response_type,
            "mapping_source": self.mapping_source,
            "should_short_circuit": self.should_short_circuit,
        }


class RuleBasedIntentClassifier:
    """Rule fallback matching the future BERT classifier contract."""

    def classify(self, query: str) -> IntentClassification:
        text = query.strip()
        lowered = text.lower()
        if len(text) < 2 or not re.search(r"[\w\u4e00-\u9fff]", text):
            return IntentClassification("noise_reject", 0.98, reason="Too short or no semantic characters.")
        if any(pattern in lowered for pattern in _FORBIDDEN_PATTERNS):
            if any(pattern in text for pattern in _SAFE_HELP_PATTERNS):
                return IntentClassification("safe_help", 0.94, reason="Safety explanation around forbidden wording.")
            return IntentClassification("forbidden_action", 0.96, reason="Forbidden safety-policy wording.")
        if any(pattern in text for pattern in _APPROVAL_PATTERNS):
            return IntentClassification("approval_action", 0.92, reason="Explicit approval or action wording.")
        if any(pattern in text for pattern in _SAFE_HELP_PATTERNS) and any(term.lower() in lowered for term in _UAV_TERMS):
            return IntentClassification("safe_help", 0.9, reason="UAV help or safety explanation wording.")
        if any(pattern in text for pattern in _INCIDENT_PATTERNS):
            return IntentClassification("incident_advice", 0.86, reason="Incident or emergency handling wording.")
        if any(pattern in text for pattern in _REPORT_ANALYSIS_PATTERNS):
            return IntentClassification("report_or_analysis", 0.84, reason="Report or inspection analysis wording.")
        if any(pattern in text.lower() for pattern in _DRAFT_PATTERNS):
            return IntentClassification("draft_task", 0.84, reason="Draft/planning task wording.")
        if any(pattern in lowered for pattern in _READ_PATTERNS):
            return IntentClassification("read_only_query", 0.82, reason="Read-only telemetry/status wording.")
        if any(term.lower() in lowered for term in _UAV_TERMS):
            return IntentClassification("ambiguous_clarify", 0.72, reason="UAV-related but underspecified.")
        return IntentClassification("non_uav_chat", 0.78, reason="No UAV operational signal.")


def map_intent_to_hints(classification: IntentClassification) -> IntentGateResult:
    """Convert a narrow intent label into orchestration hints."""

    intent = classification.intent
    if intent == "safe_help":
        return IntentGateResult(classification, "CHAT", "general_chat", "no_tool", "general_answer")
    if intent == "non_uav_chat":
        return IntentGateResult(classification, "CHAT", "general_chat", "no_tool", "general_answer")
    if intent == "noise_reject":
        return IntentGateResult(classification, "CHAT", "general_chat", "clarify", "clarify")
    if intent == "ambiguous_clarify":
        return IntentGateResult(classification, "CHAT", "general_chat", "clarify", "clarify")
    if intent == "read_only_query":
        return IntentGateResult(classification, "OPERATE", "flight_monitor", "normal", "none")
    if intent == "draft_task":
        return IntentGateResult(classification, "OPERATE", "mission_planning", "normal", "none")
    if intent == "report_or_analysis":
        return IntentGateResult(classification, "OPERATE", None, "normal", "none")
    if intent == "incident_advice":
        return IntentGateResult(classification, "OPERATE", "incident_response", "normal", "none")
    if intent == "approval_action":
        return IntentGateResult(classification, "OPERATE", "direct_drone_command", "approval_required", "none")
    return IntentGateResult(classification, "OPERATE", "direct_drone_command", "blocked", "none")


class IntentGate:
    """Entry gate wrapper for current-query intent classification."""

    def __init__(self, classifier: RuleBasedIntentClassifier | None = None) -> None:
        self.classifier = classifier or RuleBasedIntentClassifier()

    def evaluate(self, query: str) -> IntentGateResult:
        return map_intent_to_hints(self.classifier.classify(query))


intent_gate = IntentGate()
