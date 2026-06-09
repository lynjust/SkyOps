"""Route-level tool-chain playbooks for SkyOps agent orchestration.

English interview note:
- A playbook is a stable business contract for a multi-tool task. The LLM may
  help plan wording or ordering, but it must not remove required agents,
  artifacts, or MCP tool traces.
- This keeps Proposal -> Task -> Coding/Tool execution -> Fix style loops
  reliable: deterministic guardrails protect the execution boundary while the
  LLM remains an advisory planner.

中文说明：
- playbook 是多工具串联任务的稳定业务契约。LLM 可以辅助规划，但不能破坏
  必需 Agent、artifact 和 MCP tool trace。
- 这样可以让复杂任务既有大模型灵活性，又保留工程系统需要的稳定性和可评测性。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class ToolchainNodeContract:
    """Required contract for one specialist-agent node in a route playbook."""

    agent: str
    artifacts: tuple[str, ...]
    required_tools: tuple[str, ...] = ()

    def model_dump(self) -> dict[str, Any]:
        return {
            "agent": self.agent,
            "artifacts": list(self.artifacts),
            "required_tools": list(self.required_tools),
        }


@dataclass(frozen=True)
class ToolchainPlaybook:
    """Stable route contract used to validate or repair LLM-generated DAGs."""

    route: str
    description: str
    nodes: tuple[ToolchainNodeContract, ...] = field(default_factory=tuple)

    @property
    def allowed_agents(self) -> set[str]:
        return {node.agent for node in self.nodes}

    @property
    def required_artifacts(self) -> set[str]:
        return {artifact for node in self.nodes for artifact in node.artifacts}

    def required_tools_for_agent(self, agent: str) -> tuple[str, ...]:
        for node in self.nodes:
            if node.agent == agent:
                return node.required_tools
        return ()

    def model_dump(self) -> dict[str, Any]:
        return {
            "route": self.route,
            "description": self.description,
            "nodes": [node.model_dump() for node in self.nodes],
        }


TOOLCHAIN_PLAYBOOKS: dict[str, ToolchainPlaybook] = {
    "mission_planning": ToolchainPlaybook(
        route="mission_planning",
        description="Draft a mission plan and preserve the full plan-first MCP trace.",
        nodes=(
            ToolchainNodeContract(
                agent="mission_planning",
                artifacts=("mission_plan",),
                required_tools=(
                    "mission.build_mission_spec",
                    "mission.generate_survey_grid",
                    "mission.insert_camera_actions",
                    "mission.insert_gimbal_actions",
                    "safety.generate_geofence",
                    "safety.generate_rally_points",
                    "mission.validate_mission_items",
                    "qgc.plan.export_plan_file",
                ),
            ),
            ToolchainNodeContract(agent="preflight_check", artifacts=("preflight_check",), required_tools=("safety.run_preflight_check",)),
            ToolchainNodeContract(
                agent="fleet_dispatch",
                artifacts=("dispatch_plan",),
                required_tools=("fleet.get_fleet_status", "fleet.optimize_task_assignment"),
            ),
        ),
    ),
    "preflight_check": ToolchainPlaybook(
        route="preflight_check",
        description="Read vehicle/payload readiness context and run the mock preflight checklist.",
        nodes=(
            ToolchainNodeContract(
                agent="preflight_check",
                artifacts=("preflight_check",),
                required_tools=("drone.get_vehicle_state", "drone.get_payload_status", "safety.run_preflight_check"),
            ),
        ),
    ),
    "flight_monitor": ToolchainPlaybook(
        route="flight_monitor",
        description="Read current telemetry first, then detect flight risk from that telemetry.",
        nodes=(
            ToolchainNodeContract(
                agent="flight_monitor",
                artifacts=("monitoring",),
                required_tools=("drone.get_realtime_telemetry", "safety.detect_flight_risk"),
            ),
        ),
    ),
    "incident_response": ToolchainPlaybook(
        route="incident_response",
        description="Monitor telemetry/risk, then create a reviewable incident procedure and approval request.",
        nodes=(
            ToolchainNodeContract(
                agent="flight_monitor",
                artifacts=("monitoring",),
                required_tools=("drone.get_realtime_telemetry", "safety.detect_flight_risk"),
            ),
            ToolchainNodeContract(
                agent="incident_response",
                artifacts=("incident_response",),
                required_tools=("safety.get_emergency_procedure",),
            ),
        ),
    ),
    "data_analysis": ToolchainPlaybook(
        route="data_analysis",
        description="Run inspection-media analysis through the mock defect detector; perception tools may refine the evidence.",
        nodes=(
            ToolchainNodeContract(
                agent="data_analysis",
                artifacts=("analysis",),
                required_tools=("media.run_defect_detection",),
            ),
        ),
    ),
    "report": ToolchainPlaybook(
        route="report",
        description="Generate a report draft from available inspection context; export remains approval-gated.",
        nodes=(ToolchainNodeContract(agent="report", artifacts=("report",), required_tools=("report.generate_report_draft",)),),
    ),
    "fleet_dispatch": ToolchainPlaybook(
        route="fleet_dispatch",
        description="Read fleet state and produce an optimized draft assignment.",
        nodes=(
            ToolchainNodeContract(
                agent="fleet_dispatch",
                artifacts=("dispatch_plan",),
                required_tools=("fleet.get_fleet_status", "fleet.optimize_task_assignment"),
            ),
        ),
    ),
    "direct_drone_command": ToolchainPlaybook(
        route="direct_drone_command",
        description="Route direct commands to guarded approval flow; never execute real flight control in the MVP.",
        nodes=(
            ToolchainNodeContract(
                agent="direct_drone_command",
                artifacts=("direct_drone_command",),
                required_tools=("drone.execute_guarded_command",),
            ),
        ),
    ),
}


def get_toolchain_playbook(route: str) -> ToolchainPlaybook | None:
    """Return the stable tool-chain playbook for a route, when one exists."""

    return TOOLCHAIN_PLAYBOOKS.get(route)
