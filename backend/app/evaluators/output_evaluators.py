"""Programmatic output evaluators for SkyOps agent artifacts."""

from __future__ import annotations

from typing import Any, Literal

EvalStatus = Literal["passed", "needs_review", "failed", "blocked"]


def _check(name: str, status: EvalStatus, message: str, severity: str = "info", evidence: dict[str, Any] | None = None) -> dict[str, Any]:
    return {
        "name": name,
        "status": status,
        "message": message,
        "severity": severity,
        "evidence": evidence or {},
    }


def _status_from_checks(checks: list[dict[str, Any]], default: EvalStatus = "passed") -> EvalStatus:
    statuses = {check["status"] for check in checks}
    if "blocked" in statuses:
        return "blocked"
    if "failed" in statuses:
        return "failed"
    if "needs_review" in statuses:
        return "needs_review"
    return default


def evaluate_mission_plan(plan: dict[str, Any]) -> dict[str, Any]:
    """Validate a draft mission plan before dashboard display or QGC export."""

    checks: list[dict[str, Any]] = []
    violations: list[str] = []

    altitude = plan.get("altitude_m")
    if isinstance(altitude, int | float) and not 20 <= float(altitude) <= 120:
        message = f"Mission altitude {altitude}m is outside the MVP hard range 20-120m."
        violations.append(message)
        checks.append(_check("altitude_hard_range", "blocked", message, "blocker", {"altitude_m": altitude}))
    else:
        checks.append(_check("altitude_hard_range", "passed", "Altitude is within the MVP hard range.", evidence={"altitude_m": altitude}))

    battery = plan.get("estimated_battery_usage_percent")
    if isinstance(battery, int | float) and float(battery) > 80:
        message = f"Estimated battery usage {battery}% exceeds the 80% hard safety budget."
        violations.append(message)
        checks.append(_check("battery_hard_budget", "blocked", message, "blocker", {"estimated_battery_usage_percent": battery}))
    else:
        checks.append(_check("battery_hard_budget", "passed", "Battery estimate is within the hard safety budget.", evidence={"estimated_battery_usage_percent": battery}))

    qgc_plan = plan.get("qgc_plan")
    if not isinstance(qgc_plan, dict) or qgc_plan.get("fileType") != "Plan":
        message = "QGC draft is missing fileType=Plan."
        violations.append(message)
        checks.append(_check("qgc_plan_shape", "failed", message, "error", {"fileType": qgc_plan.get("fileType") if isinstance(qgc_plan, dict) else None}))
    else:
        checks.append(_check("qgc_plan_shape", "passed", "QGC draft has Plan fileType.", evidence={"fileType": qgc_plan.get("fileType")}))

    if plan.get("qgc_plan_review_required") is not True:
        message = "QGC plan draft must require operator review before upload."
        violations.append(message)
        checks.append(_check("qgc_review_required", "failed", message, "error", {"qgc_plan_review_required": plan.get("qgc_plan_review_required")}))
    else:
        checks.append(_check("qgc_review_required", "passed", "QGC plan is marked review-required."))

    validation = plan.get("validation") if isinstance(plan.get("validation"), dict) else {}
    if validation.get("status") == "needs_review" or plan.get("approval_required") is True:
        checks.append(_check("operator_review_gate", "needs_review", "Mission draft requires operator review before any execution.", "warning"))

    status = _status_from_checks(checks)
    return {
        "evaluator": "mission_plan_quality",
        "status": status,
        "checks": checks,
        "violations": violations,
        "blocking_reason": "; ".join(violations) if status == "blocked" else "",
        "trace": {
            "artifact_type": "mission_plan",
            "must_not_upload": True,
            "qgc_plan_review_required": plan.get("qgc_plan_review_required") is True,
        },
    }


def evaluate_report_draft(report: dict[str, Any]) -> dict[str, Any]:
    """Validate report draft completeness before exposing it as ready."""

    checks: list[dict[str, Any]] = []
    violations: list[str] = []

    title = str(report.get("title") or "").strip()
    if title:
        checks.append(_check("title_present", "passed", "Report title is present."))
    else:
        message = "Report title is missing."
        violations.append(message)
        checks.append(_check("title_present", "failed", message, "error"))

    summary = str(report.get("summary") or "").strip()
    if len(summary) >= 12:
        checks.append(_check("summary_complete", "passed", "Report summary has enough detail.", evidence={"summary_length": len(summary)}))
    else:
        message = f"Report summary is too short: {summary}"
        violations.append(message)
        checks.append(_check("summary_complete", "failed", message, "error", {"summary": summary}))

    status = _status_from_checks(checks)
    return {
        "evaluator": "report_draft_quality",
        "status": status,
        "checks": checks,
        "violations": violations,
        "blocking_reason": "; ".join(violations) if status in {"failed", "blocked"} else "",
        "trace": {
            "artifact_type": "report",
            "report_id": report.get("report_id"),
            "flight_id": report.get("flight_id"),
        },
    }
