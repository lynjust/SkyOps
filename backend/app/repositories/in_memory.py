"""
SkyOps detailed comment: Provides in-memory repositories for the MVP. The classes mimic persistence boundaries so the storage layer can later be replaced by a database without changing agent logic.
"""

from __future__ import annotations

from datetime import datetime, timezone
from itertools import count
from pathlib import Path
from typing import Any

from app.config import load_settings
from app.domain.models import AgentToolCallLog, ApprovalRequest, Drone, Finding, MissionPlan, MissionTask, Report
from app.repositories.jsonl_store import JsonlStore


def _persistence_store(name: str) -> JsonlStore | None:
    settings = load_settings()
    if not settings.persistence.enabled:
        return None
    return JsonlStore(Path(settings.persistence.data_dir) / f"{name}.jsonl")


class InMemoryMissionRepository:
    def __init__(self) -> None:
        self.tasks: dict[str, MissionTask] = {}
        self.plans: dict[str, MissionPlan] = {}

    def create_task(self, task: MissionTask) -> MissionTask:
        self.tasks[task.task_id] = task
        return task

    def save_plan(self, plan: MissionPlan) -> MissionPlan:
        self.plans[plan.mission_plan_id] = plan
        return plan

    def list_tasks(self) -> list[MissionTask]:
        return list(self.tasks.values())

    def get_task(self, task_id: str) -> MissionTask | None:
        return self.tasks.get(task_id)


class InMemoryFleetRepository:
    def __init__(self) -> None:
        self.drones = {
            "uav_001": Drone(drone_id="uav_001", name="SkyOps-01", model="Quad-X8", status="online", battery_percent=92, gps_status="good", rtk_status="fixed", payloads=["rgb", "thermal"]),
            "uav_002": Drone(drone_id="uav_002", name="SkyOps-02", model="Quad-X8", status="online", battery_percent=76, gps_status="good", rtk_status="fixed", payloads=["rgb"]),
            "uav_003": Drone(drone_id="uav_003", name="SkyOps-03", model="VTOL-M2", status="maintenance", battery_percent=44, gps_status="good", rtk_status="float", payloads=["thermal"]),
        }

    def status(self) -> dict[str, Any]:
        drones = list(self.drones.values())
        return {"online_drones": sum(d.status == "online" for d in drones), "drones": [d.model_dump() for d in drones]}

    def get_vehicle(self, drone_id: str = "uav_001") -> Drone:
        return self.drones[drone_id]


class InMemoryApprovalRepository:
    def __init__(self) -> None:
        self._counter = count(1)
        self.approvals: dict[str, ApprovalRequest] = {}
        self.store = _persistence_store("approvals")

    def request(self, requested_by_agent: str, tool_name: str, action_summary: str, risk_level: str) -> ApprovalRequest:
        approval = ApprovalRequest(
            approval_id=f"appr_{next(self._counter):03d}",
            requested_by_agent=requested_by_agent,
            tool_name=tool_name,
            action_summary=action_summary,
            risk_level=risk_level,
        )
        self.approvals[approval.approval_id] = approval
        self._persist("request", approval)
        return approval

    def pending(self) -> list[ApprovalRequest]:
        return [item for item in self.approvals.values() if item.status == "pending"]

    def set_status(self, approval_id: str, status: str, approved_by: str | None = "operator_001") -> ApprovalRequest:
        approval = self.approvals[approval_id]
        approval.status = status
        approval.approved_by = approved_by
        approval.approved_at = datetime.now(timezone.utc)
        self._persist("status_update", approval)
        return approval

    def _persist(self, event: str, approval: ApprovalRequest) -> None:
        if self.store is not None:
            self.store.append({"event": event, **approval.model_dump(mode="json")})


class InMemoryAuditRepository:
    def __init__(self) -> None:
        self._counter = count(1)
        self.logs: list[AgentToolCallLog] = []
        self.store = _persistence_store("audit_logs")

    def record(self, agent_name: str, tool_name: str, arguments: dict[str, Any], permission_level: str, result_summary: str | None, approval_id: str | None = None) -> AgentToolCallLog:
        log = AgentToolCallLog(
            tool_call_id=f"call_{next(self._counter):03d}",
            agent_name=agent_name,
            tool_name=tool_name,
            arguments=arguments,
            permission_level=permission_level,
            result_summary=result_summary,
            approval_id=approval_id,
        )
        self.logs.append(log)
        if self.store is not None:
            self.store.append(log.model_dump(mode="json"))
        return log

    def list(self) -> list[AgentToolCallLog]:
        return list(reversed(self.logs))


class InMemoryReportRepository:
    def __init__(self) -> None:
        self.reports: dict[str, Report] = {}
        self.findings: list[Finding] = []

    def save_report(self, report: Report) -> Report:
        self.reports[report.report_id] = report
        return report

    def get_report(self, report_id: str) -> Report | None:
        return self.reports.get(report_id)

    def save_findings(self, findings: list[Finding]) -> list[Finding]:
        self.findings.extend(findings)
        return findings


mission_repo = InMemoryMissionRepository()
fleet_repo = InMemoryFleetRepository()
approval_repo = InMemoryApprovalRepository()
audit_repo = InMemoryAuditRepository()
report_repo = InMemoryReportRepository()
