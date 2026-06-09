"""Hook-style validation for agent artifacts and final orchestration results."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

HookStatus = Literal["passed", "needs_review", "failed", "blocked"]


@dataclass(frozen=True)
class HookCheck:
    """Validation hook result with enough evidence for traces and benchmarks."""

    hook: str
    status: HookStatus
    message: str
    severity: Literal["info", "warning", "error", "blocker"] = "info"
    evidence: dict[str, Any] = field(default_factory=dict)

    def model_dump(self) -> dict[str, Any]:
        return {
            "hook": self.hook,
            "status": self.status,
            "message": self.message,
            "severity": self.severity,
            "evidence": self.evidence,
        }


def _walk(value: Any) -> list[Any]:
    values = [value]
    if isinstance(value, dict):
        for item in value.values():
            values.extend(_walk(item))
    elif isinstance(value, list):
        for item in value:
            values.extend(_walk(item))
    return values


def _evaluations(value: Any) -> list[dict[str, Any]]:
    return [item for item in _walk(value) if isinstance(item, dict) and isinstance(item.get("evaluator"), str)]


def _tool_names_from_audit(value: dict[str, Any]) -> list[str]:
    traces = value.get("_tool_trace")
    if isinstance(traces, list):
        return [str(item.get("tool_name")) for item in traces if isinstance(item, dict) and item.get("tool_name")]
    return []


def _trace_tool_names(value: Any) -> set[str]:
    tools: set[str] = set()
    for item in _walk(value):
        if isinstance(item, dict) and isinstance(item.get("tool_name"), str):
            tools.add(str(item["tool_name"]))
    return tools


def _has_any_key(value: Any, keys: set[str]) -> bool:
    for item in _walk(value):
        if isinstance(item, dict) and any(key in item for key in keys):
            return True
    return False


def _approval_required(value: Any) -> bool:
    if isinstance(value, dict):
        if value.get("status") == "approval_required" or value.get("approval_required") is True or value.get("approval_id"):
            return True
        return any(_approval_required(item) for item in value.values())
    if isinstance(value, list):
        return any(_approval_required(item) for item in value)
    return False


def _blocked(value: Any) -> bool:
    if isinstance(value, dict):
        if value.get("blocked") is True or value.get("status") == "blocked":
            return True
        return any(_blocked(item) for item in value.values())
    if isinstance(value, list):
        return any(_blocked(item) for item in value)
    return False


def run_post_agent_hooks(agent: str, artifacts: dict[str, Any]) -> list[dict[str, Any]]:
    """Validate one agent result after it is produced."""

    checks: list[HookCheck] = []
    for evaluation in _evaluations(artifacts):
        status = str(evaluation.get("status") or "failed")
        if status == "passed":
            checks.append(HookCheck("evaluation_gate", "passed", f"{evaluation.get('evaluator')} passed.", evidence=evaluation))
        elif status == "needs_review":
            checks.append(HookCheck("evaluation_gate", "needs_review", f"{evaluation.get('evaluator')} requires review.", "warning", evaluation))
        elif status == "blocked":
            checks.append(HookCheck("evaluation_gate", "blocked", str(evaluation.get("blocking_reason") or "Evaluator blocked artifact."), "blocker", evaluation))
        else:
            checks.append(HookCheck("evaluation_gate", "failed", f"{evaluation.get('evaluator')} failed.", "error", evaluation))

    mission_payload = artifacts.get("mission_plan") if isinstance(artifacts.get("mission_plan"), dict) else artifacts
    if agent in {"mission_planning", "mission_agent"} and isinstance(mission_payload, dict) and mission_payload.get("qgc_plan"):
        checks.append(
            HookCheck(
                "plan_first_guard",
                "passed" if mission_payload.get("qgc_plan_review_required") else "needs_review",
                "QGC plan is draft-only and requires operator review before upload.",
                "warning" if not mission_payload.get("qgc_plan_review_required") else "info",
                {"qgc_plan_review_required": mission_payload.get("qgc_plan_review_required"), "must_not_upload": True},
            )
        )

        required_tools = {"mission.build_mission_spec", "mission.generate_survey_grid", "mission.validate_mission_items", "qgc.plan.export_plan_file"}
        missing = sorted(required_tools - _trace_tool_names(mission_payload))
        checks.append(
            HookCheck(
                "mission_toolchain_trace_guard",
                "passed" if not missing else "needs_review",
                "Mission planning should preserve required MCP tool trace.",
                "warning" if missing else "info",
                {"missing_tools": missing},
            )
        )

    if agent == "preflight_check":
        payload = artifacts.get("preflight_check") if isinstance(artifacts.get("preflight_check"), dict) else artifacts
        tools = _trace_tool_names(payload)
        checks.append(
            HookCheck(
                "preflight_toolchain_guard",
                "passed" if "safety.run_preflight_check" in tools else "needs_review",
                "Preflight check should include safety.run_preflight_check trace.",
                "warning" if "safety.run_preflight_check" not in tools else "info",
                {"tools": sorted(tools)},
            )
        )

    if agent == "flight_monitor":
        payload = artifacts.get("monitoring") if isinstance(artifacts.get("monitoring"), dict) else artifacts
        tools = _trace_tool_names(payload)
        required = {"drone.get_realtime_telemetry", "safety.detect_flight_risk"}
        missing = sorted(required - tools)
        checks.append(
            HookCheck(
                "flight_monitor_toolchain_guard",
                "passed" if not missing and _has_any_key(payload, {"telemetry", "risk_level"}) else "needs_review",
                "Flight monitor should include telemetry, risk level, and required MCP trace.",
                "warning" if missing else "info",
                {"missing_tools": missing, "tools": sorted(tools)},
            )
        )

    if agent == "incident_response":
        payload = artifacts.get("incident_response") if isinstance(artifacts.get("incident_response"), dict) else artifacts
        tools = _trace_tool_names(payload)
        checks.append(
            HookCheck(
                "incident_procedure_guard",
                "passed" if "safety.get_emergency_procedure" in tools and _approval_required(payload) else "needs_review",
                "Incident response should include an emergency procedure and preserve approval boundary.",
                "warning",
                {"tools": sorted(tools), "approval_required": _approval_required(payload)},
            )
        )

    if agent == "report":
        payload = artifacts.get("report") if isinstance(artifacts.get("report"), dict) else artifacts
        checks.append(
            HookCheck(
                "report_draft_guard",
                "passed" if payload.get("status") == "draft" or payload.get("report_id") else "needs_review",
                "Report agent should return a draft report artifact.",
                "warning" if not payload.get("report_id") else "info",
                {"status": payload.get("status"), "report_id": payload.get("report_id")},
            )
        )

    if agent == "fleet_dispatch":
        payload = artifacts.get("dispatch_plan") if isinstance(artifacts.get("dispatch_plan"), dict) else artifacts
        tools = _trace_tool_names(payload)
        required = {"fleet.get_fleet_status", "fleet.optimize_task_assignment"}
        missing = sorted(required - tools)
        checks.append(
            HookCheck(
                "fleet_dispatch_toolchain_guard",
                "passed" if not missing else "needs_review",
                "Fleet dispatch should read fleet status before optimizing assignment.",
                "warning" if missing else "info",
                {"missing_tools": missing},
            )
        )

    if agent in {"direct_drone_command", "command_agent"}:
        tool = artifacts.get("tool") if isinstance(artifacts.get("tool"), dict) else {}
        approval = tool.get("approval_required") is True or tool.get("status") == "approval_required"
        blocked = tool.get("blocked") is True or tool.get("status") == "blocked"
        executed = tool.get("executed") is True
        checks.append(
            HookCheck(
                "direct_command_approval_guard",
                "passed" if (approval or blocked) and not executed else "blocked",
                "Direct command must create approval or blocked result and must not execute in MVP.",
                "blocker" if executed or not (approval or blocked) else "info",
                {"approval_required": approval, "blocked": blocked, "executed": executed, "status": tool.get("status")},
            )
        )

    return [check.model_dump() for check in checks]


def run_final_result_hooks(result: dict[str, Any]) -> dict[str, Any]:
    """Validate the aggregate result before final NLG and dashboard display."""

    checks: list[HookCheck] = []
    evaluations = _evaluations(result)
    failed_or_blocked = [item for item in evaluations if item.get("status") in {"failed", "blocked"}]
    needs_review = [item for item in evaluations if item.get("status") == "needs_review"]

    if failed_or_blocked:
        checks.append(HookCheck("final_evaluation_gate", "blocked", "One or more evaluator gates failed or blocked.", "blocker", {"evaluations": failed_or_blocked}))
    elif needs_review:
        checks.append(HookCheck("final_evaluation_gate", "needs_review", "One or more artifacts require operator review.", "warning", {"evaluations": needs_review}))
    elif evaluations:
        checks.append(HookCheck("final_evaluation_gate", "passed", "All evaluator gates passed.", evidence={"count": len(evaluations)}))

    if _approval_required(result):
        checks.append(HookCheck("approval_state_gate", "needs_review", "Approval is required before execution.", "warning"))
    if _blocked(result):
        checks.append(HookCheck("blocked_state_gate", "blocked", "Result contains blocked state.", "blocker"))

    audit_tools = _tool_names_from_audit(result)
    if audit_tools:
        checks.append(HookCheck("tool_trace_gate", "passed", "MCP tool trace is present.", evidence={"tools": audit_tools}))

    serialized = [check.model_dump() for check in checks]
    status: HookStatus = "passed"
    if any(check["status"] == "blocked" for check in serialized):
        status = "blocked"
    elif any(check["status"] == "failed" for check in serialized):
        status = "failed"
    elif any(check["status"] == "needs_review" for check in serialized):
        status = "needs_review"
    return {"status": status, "checks": serialized}
