"""Route-specific TaskGraph planning for SkyOps specialist agents."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

from app.agents.agent_router import AgentRouteDecision
from app.orchestration.agent_protocol import get_agent_card

TaskStatus = Literal["pending", "running", "completed", "failed", "skipped"]
FailurePolicy = Literal["fail_fast", "continue"]


@dataclass
class TaskNode:
    id: str
    agent: str
    description: str
    depends_on: list[str] = field(default_factory=list)
    status: TaskStatus = "pending"
    route: str | None = None
    tool_scope: str = "restricted"
    retry_count: int = 0
    timeout_ms: int | None = None
    critical: bool = True
    parallel_group: str | None = None
    agent_card: dict[str, Any] = field(default_factory=dict)
    input_artifacts: list[str] = field(default_factory=list)
    output_artifacts: list[str] = field(default_factory=list)
    task_kind: str = "agent_task"

    def model_dump(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "agent": self.agent,
            "description": self.description,
            "depends_on": self.depends_on,
            "status": self.status,
            "route": self.route,
            "tool_scope": self.tool_scope,
            "retry_count": self.retry_count,
            "timeout_ms": self.timeout_ms,
            "critical": self.critical,
            "parallel_group": self.parallel_group,
            "agent_card": self.agent_card,
            "input_artifacts": self.input_artifacts,
            "output_artifacts": self.output_artifacts,
            "task_kind": self.task_kind,
        }


@dataclass
class TaskGraph:
    graph_id: str
    route: str
    nodes: list[TaskNode]
    mode: Literal["single_agent", "simple_dag"] = "single_agent"
    failure_policy: FailurePolicy = "fail_fast"

    def model_dump(self) -> dict[str, Any]:
        return {
            "graph_id": self.graph_id,
            "route": self.route,
            "mode": self.mode,
            "failure_policy": self.failure_policy,
            "nodes": [node.model_dump() for node in self.nodes],
        }


def plan_task_graph(route_decision: AgentRouteDecision) -> TaskGraph:
    """Create a route-specific agent-level TaskGraph from the selected route."""

    route = route_decision.route
    if route == "mission_planning":
        return TaskGraph(
            graph_id="skyops_mission_planning_dag",
            route=route,
            mode="simple_dag",
            nodes=[
                TaskNode(
                    id="mission_plan",
                    agent="mission_planning",
                    description="Draft the inspection mission and route.",
                    route=route,
                    tool_scope="L2_DRAFT",
                    agent_card=get_agent_card("mission_planning").model_dump(),
                    output_artifacts=["mission_plan"],
                ),
                TaskNode(
                    id="preflight_check",
                    agent="preflight_check",
                    description="Check readiness against the drafted mission.",
                    depends_on=["mission_plan"],
                    route=route,
                    tool_scope="L1_ANALYSIS",
                    critical=False,
                    parallel_group="post_mission_plan",
                    agent_card=get_agent_card("preflight_check").model_dump(),
                    input_artifacts=["mission_plan"],
                    output_artifacts=["preflight_check"],
                ),
                TaskNode(
                    id="dispatch_plan",
                    agent="fleet_dispatch",
                    description="Draft fleet and dock assignment for the mission.",
                    depends_on=["mission_plan"],
                    route=route,
                    tool_scope="L2_DRAFT",
                    critical=False,
                    parallel_group="post_mission_plan",
                    agent_card=get_agent_card("fleet_dispatch").model_dump(),
                    input_artifacts=["mission_plan"],
                    output_artifacts=["dispatch_plan"],
                ),
            ],
        )

    if route == "data_analysis":
        return TaskGraph(
            graph_id="skyops_data_analysis_report_dag",
            route=route,
            mode="simple_dag",
            failure_policy="continue",
            nodes=[
                TaskNode(
                    id="data_analysis",
                    agent="data_analysis",
                    description="Analyze inspection media and produce findings.",
                    route=route,
                    tool_scope="L1_ANALYSIS",
                    agent_card=get_agent_card("data_analysis").model_dump(),
                    output_artifacts=["analysis"],
                ),
                TaskNode(
                    id="report_draft",
                    agent="report",
                    description="Draft report from analysis findings.",
                    depends_on=["data_analysis"],
                    route=route,
                    tool_scope="L2_DRAFT",
                    critical=False,
                    agent_card=get_agent_card("report").model_dump(),
                    input_artifacts=["analysis"],
                    output_artifacts=["report"],
                ),
            ],
        )

    if route == "incident_response":
        return TaskGraph(
            graph_id="skyops_incident_response_dag",
            route=route,
            mode="simple_dag",
            failure_policy="continue",
            nodes=[
                TaskNode(
                    id="flight_monitor",
                    agent="flight_monitor",
                    description="Read current telemetry and detect risk.",
                    route=route,
                    tool_scope="L1_ANALYSIS",
                    critical=False,
                    agent_card=get_agent_card("flight_monitor").model_dump(),
                    output_artifacts=["monitoring"],
                ),
                TaskNode(
                    id="incident_response",
                    agent="incident_response",
                    description="Recommend emergency handling based on incident context.",
                    depends_on=["flight_monitor"],
                    route=route,
                    tool_scope="approval_capable",
                    agent_card=get_agent_card("incident_response").model_dump(),
                    input_artifacts=["monitoring"],
                    output_artifacts=["incident_response"],
                ),
            ],
        )

    tool_scope = "none" if route == "general_chat" else "restricted"
    if route == "direct_drone_command":
        tool_scope = "approval_required"
    card = get_agent_card(route).model_dump()
    output_artifact_by_route = {
        "flight_monitor": "monitoring",
        "fleet_dispatch": "dispatch_plan",
        "direct_drone_command": "direct_drone_command",
    }
    return TaskGraph(
        graph_id=f"skyops_{route}_single",
        route=route,
        nodes=[
            TaskNode(
                id=route,
                agent=route,
                description=f"Run {route} specialist.",
                route=route,
                tool_scope=tool_scope,
                retry_count=0 if route == "direct_drone_command" else 1,
                agent_card=card,
                output_artifacts=[output_artifact_by_route.get(route, route)],
            )
        ],
    )
