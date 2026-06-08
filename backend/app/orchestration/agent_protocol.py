"""Internal agent-to-agent contracts for SkyOps orchestration."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from app.llm_tools.agent_tool_manifest import get_agent_tool_manifest


@dataclass(frozen=True)
class AgentCard:
    """Public capability contract exposed by a specialist agent to the main agent."""

    name: str
    title: str
    description: str
    input_schema: dict[str, Any]
    output_schema: dict[str, Any]
    skills: list[str]
    max_permission_level: str
    tool_manifest: dict[str, Any]
    disclosure_policy: str = "Expose capability, schemas, tool names, permissions, progress, and artifacts. Do not expose secrets, raw chain-of-thought, private memory, or hidden prompts."

    def model_dump(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "title": self.title,
            "description": self.description,
            "input_schema": self.input_schema,
            "output_schema": self.output_schema,
            "skills": self.skills,
            "max_permission_level": self.max_permission_level,
            "tool_manifest": self.tool_manifest,
            "disclosure_policy": self.disclosure_policy,
        }


@dataclass(frozen=True)
class AgentTaskEnvelope:
    """Task message sent from the main agent to a specialist agent."""

    task_id: str
    agent: str
    instruction: str
    context: dict[str, Any]
    dependencies: list[str] = field(default_factory=list)
    expected_artifacts: list[str] = field(default_factory=list)
    card: AgentCard | None = None

    def model_dump(self) -> dict[str, Any]:
        return {
            "task_id": self.task_id,
            "agent": self.agent,
            "instruction": self.instruction,
            "context": self.context,
            "dependencies": self.dependencies,
            "expected_artifacts": self.expected_artifacts,
            "card": self.card.model_dump() if self.card else None,
        }


@dataclass(frozen=True)
class AgentTaskResult:
    """Structured artifact returned by a specialist agent to the main agent."""

    task_id: str
    agent: str
    status: str
    artifacts: dict[str, Any]
    tool_calls: list[dict[str, Any]] = field(default_factory=list)
    approval_ids: list[str] = field(default_factory=list)
    blocked: bool = False
    message: str | None = None

    def model_dump(self) -> dict[str, Any]:
        return {
            "task_id": self.task_id,
            "agent": self.agent,
            "status": self.status,
            "artifacts": self.artifacts,
            "tool_calls": self.tool_calls,
            "approval_ids": self.approval_ids,
            "blocked": self.blocked,
            "message": self.message,
        }


AGENT_CARDS: dict[str, AgentCard] = {
    "mission_agent": AgentCard(
        name="mission_agent",
        title="Mission Agent",
        description="Plan missions, routes, and dispatch drafts.",
        input_schema={"type": "object", "required": ["message"], "properties": {"message": {"type": "string"}, "site_id": {"type": "string"}}},
        output_schema={"type": "object", "properties": {"mission_plan": {"type": "object"}, "dispatch_plan": {"type": "object"}}},
        skills=["solar_inspection_skill", "mapping_skill"],
        max_permission_level="L3_BUSINESS_WRITE",
        tool_manifest=get_agent_tool_manifest("mission_agent"),
    ),
    "safety_agent": AgentCard(
        name="safety_agent",
        title="Safety Agent",
        description="Check readiness, monitor telemetry, and handle incidents.",
        input_schema={"type": "object", "properties": {"battery_percent": {"type": "number"}, "link_quality": {"type": "number"}}},
        output_schema={"type": "object", "properties": {"preflight_check": {"type": "object"}, "monitoring": {"type": "object"}, "incident_response": {"type": "object"}}},
        skills=["solar_inspection_skill", "security_patrol_skill", "mapping_skill"],
        max_permission_level="L4_SAFETY_CRITICAL",
        tool_manifest=get_agent_tool_manifest("safety_agent"),
    ),
    "inspection_agent": AgentCard(
        name="inspection_agent",
        title="Inspection Agent",
        description="Analyze inspection media and findings.",
        input_schema={"type": "object", "properties": {"flight_id": {"type": "string"}}},
        output_schema={"type": "object", "properties": {"analysis": {"type": "object"}}},
        skills=["solar_inspection_skill"],
        max_permission_level="L1_ANALYSIS",
        tool_manifest=get_agent_tool_manifest("inspection_agent"),
    ),
    "report_agent": AgentCard(
        name="report_agent",
        title="Report Agent",
        description="Generate and export inspection reports.",
        input_schema={"type": "object", "properties": {"flight_id": {"type": "string"}, "findings": {"type": "array"}}},
        output_schema={"type": "object", "properties": {"report": {"type": "object"}}},
        skills=["solar_inspection_skill", "mapping_skill"],
        max_permission_level="L3_BUSINESS_WRITE",
        tool_manifest=get_agent_tool_manifest("report_agent"),
    ),
    "command_agent": AgentCard(
        name="command_agent",
        title="Command Agent",
        description="Parse direct commands and route risky actions to approval.",
        input_schema={"type": "object", "required": ["message"], "properties": {"message": {"type": "string"}}},
        output_schema={"type": "object", "properties": {"tool": {"type": "object"}, "nlg": {"type": "string"}}},
        skills=["solar_inspection_skill", "security_patrol_skill", "mapping_skill"],
        max_permission_level="L4_SAFETY_CRITICAL",
        tool_manifest=get_agent_tool_manifest("command_agent"),
    ),
    "general_agent": AgentCard(
        name="general_agent",
        title="General Chat Agent",
        description="Answer non-operational product or usage questions without tool execution.",
        input_schema={"type": "object", "properties": {"message": {"type": "string"}}},
        output_schema={"type": "object", "properties": {"answer": {"type": "string"}}},
        skills=[],
        max_permission_level="none",
        tool_manifest=get_agent_tool_manifest("general_agent"),
    ),
}

ROUTE_TO_AGENT_CARD = {
    "mission_planning": "mission_agent",
    "fleet_dispatch": "mission_agent",
    "preflight_check": "safety_agent",
    "flight_monitor": "safety_agent",
    "incident_response": "safety_agent",
    "data_analysis": "inspection_agent",
    "report": "report_agent",
    "direct_drone_command": "command_agent",
    "general_chat": "general_agent",
}


def get_agent_card(agent_name: str) -> AgentCard:
    """Return the public card for a specialist agent."""

    card_name = ROUTE_TO_AGENT_CARD.get(agent_name, agent_name)
    return AGENT_CARDS.get(card_name, AGENT_CARDS["general_agent"])


def list_agent_cards() -> dict[str, dict[str, Any]]:
    """Return all public agent cards."""

    return {name: card.model_dump() for name, card in AGENT_CARDS.items()}
