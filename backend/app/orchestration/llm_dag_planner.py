"""Optional Route-specific TaskGraph Planner with strict fallback to rule-first graphs."""

from __future__ import annotations

import json
import logging
import time
from typing import Any

from app.agents.agent_router import AgentRouteDecision
from app.config import load_settings
from app.llm_client import chat_completion, parse_json_content
from app.llm_tools.skills.toolchain_playbooks import get_toolchain_playbook
from app.llm_tools.tool_filter import filter_agent_cards_for_planner
from app.orchestration.agent_protocol import list_agent_cards
from app.orchestration.task_graph import TaskGraph, TaskNode, plan_task_graph
from app.prompts.skyops_prompts import MAIN_DAG_PLANNER_PROMPT

logger = logging.getLogger("skyops.route_taskgraph_planner")


def plan_task_graph_with_llm(message: str, context: dict[str, Any], route_decision: AgentRouteDecision) -> tuple[TaskGraph | None, dict[str, Any]]:
    """Return an LLM-planned DAG when enabled and valid."""

    settings = load_settings()
    if not settings.agentic.llm_dag_planner_enabled or not settings.llm.api_key or not settings.llm.base_url:
        return None, {"used": False, "reason": "disabled_or_not_configured"}

    filtered_agent_cards = filter_agent_cards_for_planner(
        message=message,
        route=route_decision.route,
        agent_cards=list_agent_cards(),
    )
    payload = {
        "rewritten_message": message,
        "context": context,
        "route_decision": route_decision.model_dump(),
        "agent_cards": filtered_agent_cards,
        "route_playbook": _playbook_payload(route_decision.route),
    }
    started = time.time()
    result = chat_completion(
        messages=[
            {"role": "system", "content": MAIN_DAG_PLANNER_PROMPT},
            {"role": "user", "content": json.dumps(payload, ensure_ascii=False, default=str)[:12000]},
        ],
        purpose="taskgraph_planner",
        timeout=45.0,
        temperature=0,
    )
    if not result.used:
        return None, {"used": False, "reason": result.error, "cost_ms": result.cost_ms}
    parsed, parse_error = parse_json_content(result.payload)
    if parse_error or not parsed:
        logger.warning("LLM Route-specific TaskGraph Planner parse failed: %s", parse_error)
        return None, {"used": False, "reason": parse_error or "empty_json", "cost_ms": round((time.time() - started) * 1000, 2)}
    try:
        graph = _parse_graph(parsed, route_decision.route)
        valid, reason = _validate_against_playbook(route_decision, graph)
        if not valid:
            fallback = plan_task_graph(route_decision)
            return fallback, {
                "used": True,
                "cost_ms": result.cost_ms,
                "graph_id": fallback.graph_id,
                "fallback": "route_playbook",
                "reason": reason,
                "tool_filter": _planner_tool_filter_debug(filtered_agent_cards),
            }
        return graph, {
            "used": True,
            "cost_ms": result.cost_ms,
            "graph_id": graph.graph_id,
            "tool_filter": _planner_tool_filter_debug(filtered_agent_cards),
        }
    except ValueError as exc:
        logger.warning("LLM Route-specific TaskGraph Planner failed: %s", exc)
        return None, {"used": False, "reason": str(exc), "cost_ms": round((time.time() - started) * 1000, 2)}


def _parse_graph(payload: dict[str, Any], route: str) -> TaskGraph:
    if not isinstance(payload, dict):
        raise ValueError("DAG payload must be an object")
    nodes_payload = payload.get("nodes")
    if not isinstance(nodes_payload, list) or not nodes_payload:
        raise ValueError("DAG must contain nodes")
    nodes: list[TaskNode] = []
    for item in nodes_payload:
        if not isinstance(item, dict):
            raise ValueError("DAG node must be an object")
        agent = str(item.get("agent") or "")
        if not agent:
            raise ValueError("DAG node agent is required")
        nodes.append(
            TaskNode(
                id=str(item.get("id") or agent),
                agent=agent,
                description=str(item.get("description") or f"Run {agent}."),
                depends_on=[str(dep) for dep in item.get("depends_on", []) if dep],
                route=route,
                tool_scope=str(item.get("tool_scope") or "restricted"),
                critical=bool(item.get("critical", True)),
                parallel_group=item.get("parallel_group") if isinstance(item.get("parallel_group"), str) else None,
                input_artifacts=[str(value) for value in item.get("input_artifacts", []) if value],
                output_artifacts=[str(value) for value in item.get("output_artifacts", []) if value],
            )
        )
    if route == "direct_drone_command" and len(nodes) != 1:
        raise ValueError("direct_drone_command must remain a single-node graph")
    return TaskGraph(
        graph_id=str(payload.get("graph_id") or f"skyops_{route}_llm_dag"),
        route=route,
        nodes=nodes,
        mode="simple_dag" if len(nodes) > 1 else "single_agent",
        failure_policy=str(payload.get("failure_policy") or "fail_fast"),  # type: ignore[arg-type]
    )


def _playbook_payload(route: str) -> dict[str, Any] | None:
    playbook = get_toolchain_playbook(route)
    return playbook.model_dump() if playbook else None


def _planner_tool_filter_debug(agent_cards: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """Expose compact planner-side tool filtering diagnostics."""

    debug: dict[str, Any] = {}
    for name, card in agent_cards.items():
        manifest = card.get("tool_manifest") if isinstance(card.get("tool_manifest"), dict) else {}
        debug[name] = {
            "selected_count": len(manifest.get("mcp_tools", [])) if isinstance(manifest.get("mcp_tools"), list) else 0,
            "required_tools": manifest.get("required_tools", []),
            "dropped_tools_count": manifest.get("dropped_tools_count", 0),
            "filter_debug": manifest.get("filter_debug", {}),
        }
    return debug


def _validate_against_playbook(route_decision: AgentRouteDecision, graph: TaskGraph) -> tuple[bool, str | None]:
    """Keep LLM DAGs inside stable route-level tool-chain contracts.

    English: for known operational routes, the LLM planner is advisory. It may
    reorder optional nodes, but it cannot drop the required primary agent or
    rename stable artifacts because downstream evaluators, dashboards, and
    memory slots depend on those artifact keys.
    中文：对已知业务路由，LLM DAG 只能做辅助规划，不能删除必需节点或改名
    artifact，否则 MCP tool trace 和下游面板都会不稳定。
    """

    playbook = get_toolchain_playbook(route_decision.route)
    if playbook is None:
        return True, None
    agents = {node.agent for node in graph.nodes}
    if not agents.issubset(playbook.allowed_agents):
        return False, f"llm_graph_has_agents_outside_playbook:{sorted(agents - playbook.allowed_agents)}"
    output_artifacts = {artifact for node in graph.nodes for artifact in node.output_artifacts}
    missing_artifacts = playbook.required_artifacts - output_artifacts
    if missing_artifacts:
        return False, f"llm_graph_missing_required_artifacts:{sorted(missing_artifacts)}"
    for contract in playbook.nodes:
        if contract.artifacts and contract.agent not in agents:
            return False, f"llm_graph_missing_required_agent:{contract.agent}"
    return True, None
