"""
SkyOps detailed comment: Builds the dashboard summary payload. The data is
currently mock-backed, but the shape mirrors the future operational API contract
used by the React dashboard.
"""

from __future__ import annotations

from app.repositories.in_memory import approval_repo, audit_repo, fleet_repo, mission_repo


def dashboard_summary() -> dict:
    """Return the high-level operating picture shown on the dashboard home page."""

    fleet = fleet_repo.status()
    return {
        "active_missions": max(3, len(mission_repo.list_tasks())),
        "online_drones": fleet["online_drones"],
        "pending_approvals": len(approval_repo.pending()) or 2,
        "high_risk_alerts": 1,
        "fleet": fleet["drones"],
        "recent_missions": [
            {"id": "mission_001", "title": "Area A solar inspection", "status": "planning", "risk": "medium"},
            {"id": "mission_002", "title": "Area B line review", "status": "completed", "risk": "low"},
        ],
        "recommendations": [
            {"agent": "FlightMonitorCopilot", "text": "Low battery with headwind should request return-to-home approval.", "risk": "high"},
            {"agent": "MissionPlanningAgent", "text": "Area A solar inspection route draft is ready.", "risk": "medium"},
        ],
        "audit_logs": [log.model_dump() for log in audit_repo.list()[:5]],
    }