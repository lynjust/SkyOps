"""Prompt-chain trace model for SkyOps main-agent workflow."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

from app.prompts.skyops_prompts import (
    AGENT_ROUTER_SYSTEM_PROMPT,
    ARBITRATION_SYSTEM_PROMPT,
    MAIN_DAG_PLANNER_PROMPT,
    NLG_PROMPT_TEMPLATE,
    REWRITE_SYSTEM_PROMPT,
    SUB_AGENT_TOOL_PROMPT_TEMPLATE,
)

GateStatus = Literal["pass", "blocked", "approval_required", "skipped", "pending", "failed"]
StageStatus = Literal["pending", "running", "completed", "blocked", "skipped", "failed"]


@dataclass(frozen=True)
class PromptGate:
    """Programmatic check between prompt-chain stages."""

    name: str
    status: GateStatus
    rule: str
    message: str

    def model_dump(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "status": self.status,
            "rule": self.rule,
            "message": self.message,
        }


@dataclass(frozen=True)
class PromptChainStage:
    """One visible stage in the fixed SkyOps prompt chain."""

    id: str
    name: str
    description: str
    prompt_ref: str
    input_artifacts: list[str]
    output_artifacts: list[str]
    gate: PromptGate
    status: StageStatus = "pending"
    calls_llm: bool = True
    disclosure: str = "Expose stage name, prompt reference, artifacts, gate status, and result summary only."
    result_summary: str | None = None

    def model_dump(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "description": self.description,
            "prompt_ref": self.prompt_ref,
            "input_artifacts": self.input_artifacts,
            "output_artifacts": self.output_artifacts,
            "gate": self.gate.model_dump(),
            "status": self.status,
            "calls_llm": self.calls_llm,
            "disclosure": self.disclosure,
            "result_summary": self.result_summary,
        }


@dataclass(frozen=True)
class PromptChainTrace:
    """Runtime prompt-chain trace returned to the dashboard."""

    chain_id: str
    pattern: str
    description: str
    stages: list[PromptChainStage] = field(default_factory=list)
    blocked: bool = False
    approval_required: bool = False

    def model_dump(self) -> dict[str, Any]:
        return {
            "chain_id": self.chain_id,
            "pattern": self.pattern,
            "description": self.description,
            "stages": [stage.model_dump() for stage in self.stages],
            "blocked": self.blocked,
            "approval_required": self.approval_required,
        }


PROMPT_CHAIN_PROMPTS = {
    "rewrite": REWRITE_SYSTEM_PROMPT,
    "arbitration": ARBITRATION_SYSTEM_PROMPT,
    "route": AGENT_ROUTER_SYSTEM_PROMPT,
    "dag_planner": MAIN_DAG_PLANNER_PROMPT,
    "sub_agent_tool": SUB_AGENT_TOOL_PROMPT_TEMPLATE,
    "final_nlg": NLG_PROMPT_TEMPLATE,
}


def build_prompt_chain_trace(
    *,
    original_message: str,
    rewritten_message: str,
    orchestration_plan: Any | None = None,
    route_decision: Any | None = None,
    result: dict[str, Any] | None = None,
    final_nlg_debug: dict[str, Any] | None = None,
    rewrite_debug: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build a safe-to-display prompt-chain trace from orchestration state."""

    result = result or {}
    route = _route_dump(route_decision)
    orchestration = _dump(orchestration_plan)
    task_graph = _task_graph(orchestration)
    planner_debug = orchestration.get("planner_debug") if isinstance(orchestration.get("planner_debug"), dict) else {}
    agent_results = result.get("_agent_results") if isinstance(result.get("_agent_results"), list) else []
    blocked = _contains_blocked(result)
    approval_ids = _collect_approval_ids(result)
    arbitration_label = str(route.get("arbitration_label") or "")
    route_name = str(route.get("route") or task_graph.get("route") or "unknown")

    stages = [
        PromptChainStage(
            id="rewrite",
            name="Input Rewrite",
            description="Resolve context references and normalize the current user request.",
            prompt_ref="REWRITE_SYSTEM_PROMPT",
            input_artifacts=["original_message", "conversation_memory"],
            output_artifacts=["rewritten_message"],
            gate=PromptGate(
                name="rewrite_non_empty",
                status="pass" if rewritten_message.strip() else "failed",
                rule="rewritten_message must be non-empty and must not claim execution happened.",
                message="Rewritten request is ready." if rewritten_message.strip() else "Rewrite produced an empty request.",
            ),
            status="completed" if rewritten_message.strip() else "failed",
            calls_llm=bool(rewrite_debug and rewrite_debug.get("used")),
            result_summary=_summary(rewritten_message or original_message),
        ),
        PromptChainStage(
            id="arbitration",
            name="Operational Arbitration",
            description="Classify the rewritten request as operational, help, general chat, or invalid input.",
            prompt_ref="ARBITRATION_SYSTEM_PROMPT",
            input_artifacts=["rewritten_message"],
            output_artifacts=["arbitration_label"],
            gate=PromptGate(
                name="label_gate",
                status="pass" if arbitration_label in {"OPERATE", "CHAT"} else "pending",
                rule="label must be one of OPERATE/CHAT; only OPERATE enters specialist execution.",
                message=f"Arbitration label: {arbitration_label or 'pending'}.",
            ),
            status="completed" if arbitration_label else "pending",
            calls_llm=route.get("arbitration_source") == "llm",
            result_summary=str(route.get("arbitration_reason") or route.get("reason") or ""),
        ),
        PromptChainStage(
            id="route",
            name="Specialist Routing",
            description="Select the specialist route used to create the route-specific TaskGraph.",
            prompt_ref="AGENT_ROUTER_SYSTEM_PROMPT",
            input_artifacts=["rewritten_message", "arbitration_label"],
            output_artifacts=["route_decision"],
            gate=PromptGate(
                name="route_confidence_gate",
                status="pass" if route_name != "unknown" else "pending",
                rule="route must be known; safety-sensitive commands must not route to general_chat.",
                message=f"Selected route: {route_name}.",
            ),
            status="completed" if route_name != "unknown" else "pending",
            calls_llm=route.get("source") == "llm",
            result_summary=str(route.get("reason") or ""),
        ),
        PromptChainStage(
            id="task_graph",
            name="Route-specific TaskGraph Planner",
            description="Build agent-level tasks from the selected route before any tool execution.",
            prompt_ref="MAIN_DAG_PLANNER_PROMPT" if planner_debug.get("used") else "PROGRAMMATIC_TASK_GRAPH",
            input_artifacts=["route_decision", "agent_cards"],
            output_artifacts=["task_graph"],
            gate=PromptGate(
                name="dag_shape_gate",
                status="pass" if task_graph.get("nodes") else "pending",
                rule="task_graph must contain at least one route-specific node and every node must have an Agent Card.",
                message=f"{len(task_graph.get('nodes', []))} task node(s) planned.",
            ),
            status="completed" if task_graph.get("nodes") else "pending",
            calls_llm=bool(planner_debug.get("used")),
            result_summary=str(planner_debug.get("graph_id") or task_graph.get("graph_id") or planner_debug.get("reason") or ""),
        ),
        PromptChainStage(
            id="sub_agent_tasks",
            name="Sub-Agent Tool Chain",
            description="Each child task uses its Agent Card and tool manifest to produce structured artifacts.",
            prompt_ref="SUB_AGENT_TOOL_PROMPT_TEMPLATE",
            input_artifacts=["task_envelope", "agent_card", "tool_manifest", "input_artifacts"],
            output_artifacts=["agent_artifacts", "tool_calls", "approval_ids", "blocked"],
            gate=PromptGate(
                name="manifest_scope_gate",
                status="pass" if agent_results else "pending",
                rule="sub-agent tools must be present in that agent's manifest and pass MCPGateway policy.",
                message=f"{len(agent_results)} sub-agent result(s) returned.",
            ),
            status="completed" if agent_results else "pending",
            calls_llm=False,
            result_summary=", ".join(sorted(str(item.get("agent", "")) for item in agent_results if isinstance(item, dict))) or None,
        ),
        PromptChainStage(
            id="result_gate",
            name="Safety Result Gate",
            description="Normalize approval_required, blocked, and artifact states before final NLG.",
            prompt_ref="PROGRAMMATIC_RESULT_GATE",
            input_artifacts=["agent_artifacts", "tool_calls", "approval_ids"],
            output_artifacts=["safe_response_context"],
            gate=PromptGate(
                name="safety_policy_gate",
                status="blocked" if blocked else "approval_required" if approval_ids else "pass" if result else "pending",
                rule="blocked results must remain blocked; safety-critical actions must remain approval_required.",
                message=_result_gate_message(blocked, approval_ids, result),
            ),
            status="blocked" if blocked else "completed" if result else "pending",
            calls_llm=False,
            result_summary=f"approvals={len(approval_ids)}, blocked={blocked}",
        ),
        PromptChainStage(
            id="final_nlg",
            name="Final NLG",
            description="Generate the final user-facing answer from safe structured artifacts.",
            prompt_ref="NLG_PROMPT_TEMPLATE",
            input_artifacts=["original_message", "rewritten_message", "safe_response_context"],
            output_artifacts=["assistant_message"],
            gate=PromptGate(
                name="no_fake_execution_gate",
                status="pass" if final_nlg_debug is not None else "pending",
                rule="final answer must not claim real drone execution; only planning, mock, approval, or blocked status.",
                message="Final response synthesized." if final_nlg_debug is not None else "Waiting for final response synthesis.",
            ),
            status="completed" if final_nlg_debug is not None else "pending",
            calls_llm=bool(final_nlg_debug and final_nlg_debug.get("used")),
            result_summary=str(final_nlg_debug.get("reason") if final_nlg_debug else ""),
        ),
    ]

    return PromptChainTrace(
        chain_id="skyops_main_agent_prompt_chain",
        pattern="prompt_chaining",
        description="Rewrite -> arbitration gate -> routing -> route-specific TaskGraph planning -> sub-agent/tool execution -> safety gate -> final NLG.",
        stages=stages,
        blocked=blocked,
        approval_required=bool(approval_ids),
    ).model_dump()


def _dump(value: Any) -> dict[str, Any]:
    if value is None:
        return {}
    if hasattr(value, "model_dump"):
        return value.model_dump()
    if isinstance(value, dict):
        return value
    return {}


def _route_dump(route_decision: Any) -> dict[str, Any]:
    dumped = _dump(route_decision)
    if not dumped and isinstance(route_decision, dict):
        dumped = route_decision
    return dumped


def _task_graph(orchestration: dict[str, Any]) -> dict[str, Any]:
    task_graph = orchestration.get("task_graph")
    return task_graph if isinstance(task_graph, dict) else {}


def _collect_approval_ids(value: Any) -> list[str]:
    found: list[str] = []
    if isinstance(value, dict):
        approval_id = value.get("approval_id")
        if isinstance(approval_id, str) and approval_id:
            found.append(approval_id)
        approval_ids = value.get("approval_ids")
        if isinstance(approval_ids, list):
            found.extend(str(item) for item in approval_ids if item)
        for item in value.values():
            found.extend(_collect_approval_ids(item))
    elif isinstance(value, list):
        for item in value:
            found.extend(_collect_approval_ids(item))
    return list(dict.fromkeys(found))


def _contains_blocked(value: Any) -> bool:
    if isinstance(value, dict):
        if value.get("status") == "blocked" or value.get("blocked") is True:
            return True
        return any(_contains_blocked(item) for item in value.values())
    if isinstance(value, list):
        return any(_contains_blocked(item) for item in value)
    return False


def _result_gate_message(blocked: bool, approval_ids: list[str], result: dict[str, Any]) -> str:
    if blocked:
        return "A downstream tool or agent returned blocked; final NLG must preserve the block."
    if approval_ids:
        return f"Approval required: {', '.join(approval_ids)}."
    if result:
        return "Artifacts are safe for final NLG."
    return "Waiting for agent artifacts."


def _summary(value: str, max_len: int = 80) -> str:
    normalized = " ".join(value.split())
    return normalized if len(normalized) <= max_len else f"{normalized[:max_len]}..."
