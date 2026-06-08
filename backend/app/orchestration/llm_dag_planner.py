"""Optional Route-specific TaskGraph Planner with strict fallback to rule-first graphs."""

from __future__ import annotations

import json
import logging
import time
from typing import Any

from app.agents.agent_router import AgentRouteDecision
from app.config import load_settings
from app.llm_client import chat_completion, parse_json_content
from app.orchestration.agent_protocol import list_agent_cards
from app.orchestration.task_graph import TaskGraph, TaskNode
from app.prompts.skyops_prompts import MAIN_DAG_PLANNER_PROMPT

logger = logging.getLogger("skyops.route_taskgraph_planner")


def plan_task_graph_with_llm(message: str, context: dict[str, Any], route_decision: AgentRouteDecision) -> tuple[TaskGraph | None, dict[str, Any]]:
    """Return an LLM-planned DAG when enabled and valid."""

    settings = load_settings()
    if not settings.agentic.llm_dag_planner_enabled or not settings.llm.api_key or not settings.llm.base_url:
        return None, {"used": False, "reason": "disabled_or_not_configured"}

    payload = {
        "rewritten_message": message,
        "context": context,
        "route_decision": route_decision.model_dump(),
        "agent_cards": list_agent_cards(),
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
        return graph, {"used": True, "cost_ms": result.cost_ms, "graph_id": graph.graph_id}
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
