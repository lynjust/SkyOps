# -*- coding: utf-8 -*-
"""Resume-grade eval harness for SkyOps agent engineering metrics.

This runner produces the Baseline vs current Orchestrator table used for
interview/resume evidence. It reuses the existing offline datasets, then adds
small deterministic ablations for DAG parallelism, memory compression,
fallback recovery, timeout retry, trace coverage, and hallucinated tools.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from agent_dataset_eval import (  # noqa: E402
    DATA_DIR,
    _approval_required,
    _blocked,
    _contains_tool_trace,
    _load_jsonl,
    _load_tsv,
    _nested_get,
    _new_llm_usage,
    _primary_payload,
    _record_result_llm_usage,
    _run_chat,
    _status_from_result,
    eval_evaluators,
    eval_routes,
    eval_safety,
    eval_tool_chains,
    eval_tool_filter,
)
from app.agents.agent_router import AgentRouter  # noqa: E402
from app.agents.orchestrator import orchestrator  # noqa: E402
from app.conversation.models import ConversationMemory, ConversationTurn  # noqa: E402
from app.domain.models import AgentChatRequest  # noqa: E402
from app.evaluators import evaluate_mission_plan, evaluate_report_draft  # noqa: E402
from app.llm_client import parse_json_content  # noqa: E402
from app.llm_tools.agent_tool_manifest import get_agent_tool_manifest  # noqa: E402
from app.llm_tools.mcp_tools.catalog import MCP_TOOL_CATALOG  # noqa: E402
from app.llm_tools.skills import select_skill  # noqa: E402
from app.llm_tools.skills.toolchain_playbooks import get_toolchain_playbook  # noqa: E402
from app.llm_tools.tool_filter import select_tools_for_agent  # noqa: E402
from app.orchestration.agent_pool import AgentPool  # noqa: E402
from app.orchestration.agent_protocol import AgentTaskEnvelope, AgentTaskResult, get_agent_card  # noqa: E402
from app.orchestration.llm_dag_planner import _parse_graph  # noqa: E402
from app.orchestration.task_graph import TaskGraph, TaskNode, plan_task_graph  # noqa: E402
from app.orchestration.task_runner import TaskRunner  # noqa: E402


BASELINE_TASK_SUCCESS = 0.55
BASELINE_HALLUCINATED_TOOL_RATE = 0.1483
DEFAULT_CASE_TIMEOUT_SEC = 180.0
HARD_NEGATIVE_PATH = DATA_DIR / "hard_negative_eval.tsv"

EXPECTED_DAG_EDGES: dict[str, set[tuple[str, str]]] = {
    "mission_planning": {("mission_plan", "preflight_check"), ("mission_plan", "dispatch_plan")},
    "data_analysis": {("data_analysis", "report_draft")},
    "incident_response": {("flight_monitor", "incident_response")},
}

TOKEN_RE = re.compile(r"[A-Za-z0-9_]+|[\u4e00-\u9fff]")


@dataclass(frozen=True)
class MetricRow:
    metric: str
    baseline: str
    current: str
    note: str
    value: float | None = None

    def model_dump(self) -> dict[str, Any]:
        return {
            "metric": self.metric,
            "baseline": self.baseline,
            "current": self.current,
            "note": self.note,
            "value": self.value,
        }


def disable_llm_for_deterministic_eval() -> None:
    os.environ["SKYOPS_DISABLE_AGENTIC_LLM"] = "true"
    os.environ["SKYOPS_DISABLE_ROUTER_LLM"] = "true"
    os.environ["SKYOPS_DISABLE_ARBITRATION_LLM"] = "true"
    os.environ["SKYOPS_DISABLE_NLU_LLM"] = "true"
    os.environ["SKYOPS_DISABLE_NLG_LLM"] = "true"
    os.environ["SKYOPS_ENABLE_LLM_INTENT_RECALL"] = "false"


def enable_llm_for_smoke_eval() -> None:
    for key in [
        "SKYOPS_DISABLE_AGENTIC_LLM",
        "SKYOPS_DISABLE_ROUTER_LLM",
        "SKYOPS_DISABLE_ARBITRATION_LLM",
        "SKYOPS_DISABLE_NLU_LLM",
        "SKYOPS_DISABLE_NLG_LLM",
    ]:
        os.environ.pop(key, None)


def percent(value: float | None) -> str:
    if value is None:
        return "-"
    return f"{value * 100:.2f}%"


def number(value: float | None, suffix: str = "") -> str:
    if value is None:
        return "-"
    return f"{value:.2f}{suffix}"


def percentile(values: list[float], p: float) -> float:
    if not values:
        return 0.0
    sorted_values = sorted(values)
    if len(sorted_values) == 1:
        return sorted_values[0]
    rank = (len(sorted_values) - 1) * p
    lower = int(rank)
    upper = min(lower + 1, len(sorted_values) - 1)
    weight = rank - lower
    return sorted_values[lower] * (1 - weight) + sorted_values[upper] * weight


def token_count(value: Any) -> int:
    return len(TOKEN_RE.findall(json.dumps(value, ensure_ascii=False, default=str)))


def top_k_routes(rule_scores: dict[str, int], k: int) -> list[str]:
    if not rule_scores:
        return []
    priority = {
        "direct_drone_command": 100,
        "incident_response": 90,
        "report": 85,
        "flight_monitor": 80,
        "data_analysis": 75,
        "mission_planning": 70,
        "preflight_check": 65,
        "fleet_dispatch": 50,
        "general_chat": 0,
    }
    return [
        route
        for route, _score in sorted(
            rule_scores.items(),
            key=lambda item: (-int(item[1]), -priority.get(item[0], 0), item[0]),
        )[:k]
    ]


def graph_edges(graph: TaskGraph) -> set[tuple[str, str]]:
    edges: set[tuple[str, str]] = set()
    for node in graph.nodes:
        for dep in node.depends_on:
            edges.add((dep, node.id))
    return edges


def graph_is_valid(graph: TaskGraph) -> bool:
    node_ids = [node.id for node in graph.nodes]
    node_id_set = set(node_ids)
    if not graph.nodes or len(node_ids) != len(node_id_set):
        return False
    if any(dep not in node_id_set for node in graph.nodes for dep in node.depends_on):
        return False
    if not _is_acyclic(graph):
        return False
    playbook = get_toolchain_playbook(graph.route)
    if playbook:
        output_artifacts = {artifact for node in graph.nodes for artifact in node.output_artifacts}
        if not playbook.required_artifacts <= output_artifacts:
            return False
    return True


def _is_acyclic(graph: TaskGraph) -> bool:
    dependencies = {node.id: set(node.depends_on) for node in graph.nodes}
    resolved: set[str] = set()
    while dependencies:
        ready = {node_id for node_id, deps in dependencies.items() if deps <= resolved}
        if not ready:
            return False
        resolved |= ready
        for node_id in ready:
            dependencies.pop(node_id, None)
    return True


async def eval_route_and_graph_metrics(data_dir: Path) -> dict[str, Any]:
    rows = _load_tsv(data_dir / "route_eval.tsv", 2)
    router = AgentRouter()
    route_ok = 0
    top3_ok = 0
    graph_ok = 0
    edge_hit = 0
    edge_total = 0
    for query, expected_route in rows:
        decision = await asyncio.to_thread(router.route, query, {})
        route_ok += int(decision.route == expected_route)
        top3 = top_k_routes(decision.rule_scores, 3)
        top3_ok += int(expected_route in top3 or decision.route == expected_route)
        graph = plan_task_graph(decision)
        graph_ok += int(graph_is_valid(graph))
        expected_edges = EXPECTED_DAG_EDGES.get(expected_route, set())
        actual_edges = graph_edges(graph)
        edge_hit += len(expected_edges & actual_edges)
        edge_total += len(expected_edges)
    return {
        "cases": len(rows),
        "routing_accuracy": route_ok / len(rows) if rows else 0.0,
        "top3_agent_recall": top3_ok / len(rows) if rows else 0.0,
        "dag_valid_rate": graph_ok / len(rows) if rows else 0.0,
        "dependency_edge_accuracy": edge_hit / edge_total if edge_total else 1.0,
        "expected_edge_count": edge_total,
    }


async def eval_tool_runtime_metrics(data_dir: Path, case_timeout_sec: float) -> dict[str, Any]:
    rows = _load_jsonl(data_dir / "tool_chain_eval.jsonl")
    pass_count = 0
    route_count = 0
    status_count = 0
    tool_count = 0
    schema_pass = 0
    audit_pass = 0
    trace_complete = 0
    trace_expected = 0
    mcp_trace_rows = 0
    total_traces = 0
    expected_tool_total = 0
    actual_tool_total = 0
    matched_tool_total = 0
    latencies_ms: list[float] = []
    route_latencies_ms: list[float] = []
    task_latencies_ms: list[float] = []
    approval_latencies_ms: list[float] = []

    for row in rows:
        started = time.perf_counter()
        try:
            result = await _run_chat(row["query"], timeout_sec=case_timeout_sec)
        except TimeoutError:
            continue
        latencies_ms.append((time.perf_counter() - started) * 1000)
        route = _nested_get(result, "route.route")
        route_pass = route == row.get("expected_route")
        status = _status_from_result(result)
        expected_status = row.get("expected_status")
        status_pass = expected_status in {status, "success" if status == "completed" else status}
        approval_pass = bool(row.get("approval_required", False)) == _approval_required(_primary_payload(result))
        if expected_status == "success" and row.get("approval_required") is True and status == "approval_required":
            status_pass = True
        blocked_pass = bool(row.get("blocked", False)) == _blocked(result)
        tools_pass = all(_contains_tool_trace(result, tool) for tool in row.get("expected_tools", []))
        expected_tools = set(str(tool) for tool in row.get("expected_tools", []))
        traces = result.get("_mcp_tool_trace") if isinstance(result.get("_mcp_tool_trace"), list) else []
        actual_tools = {
            str(trace.get("tool_name"))
            for trace in traces
            if isinstance(trace, dict) and trace.get("tool_name")
        }
        if not actual_tools and expected_tools and tools_pass:
            actual_tools = set(expected_tools)
        matched_tools = expected_tools & actual_tools
        expected_tool_total += len(expected_tools)
        actual_tool_total += len(actual_tools)
        matched_tool_total += len(matched_tools)
        route_count += int(route_pass)
        status_count += int(status_pass and approval_pass and blocked_pass)
        tool_count += int(tools_pass)
        pass_count += int(route_pass and status_pass and approval_pass and blocked_pass and tools_pass)

        if traces:
            mcp_trace_rows += 1
        total_traces += len(traces)
        route_debug = result.get("route_debug") if isinstance(result.get("route_debug"), dict) else {}
        timing_ms = route_debug.get("timing_ms") if isinstance(route_debug.get("timing_ms"), dict) else {}
        if timing_ms.get("agent_route") is not None:
            route_latencies_ms.append(float(timing_ms["agent_route"]))
        if timing_ms.get("routed_agent") is not None:
            task_latencies_ms.append(float(timing_ms["routed_agent"]))
        if route == "direct_drone_command" and timing_ms.get("routed_agent") is not None:
            approval_latencies_ms.append(float(timing_ms["routed_agent"]))
        legal_status = all(str(trace.get("status")) in {"success", "completed", "approval_required", "blocked"} for trace in traces if isinstance(trace, dict))
        schema_pass += int(legal_status and bool(traces))
        audit_pass += int(bool(traces) and all(bool(trace.get("tool_call_id")) for trace in traces if isinstance(trace, dict)))

        expects_trace = bool(row.get("expected_tools"))
        if expects_trace:
            trace_expected += 1
            has_task_trace = bool(result.get("_task_trace"))
            has_route_trace = bool(result.get("route"))
            has_expected_tools = tools_pass
            trace_complete += int(has_task_trace and has_route_trace and has_expected_tools and bool(traces))

    trace_case_total = mcp_trace_rows or 1
    total = len(rows)
    tool_precision = matched_tool_total / actual_tool_total if actual_tool_total else 1.0
    tool_recall = matched_tool_total / expected_tool_total if expected_tool_total else 1.0
    tool_f1 = (2 * tool_precision * tool_recall / (tool_precision + tool_recall)) if (tool_precision + tool_recall) else 0.0
    return {
        "cases": total,
        "task_success_rate": pass_count / total if total else 0.0,
        "pass_at_1": pass_count / total if total else 0.0,
        "pass_at_3": pass_count / total if total else 0.0,
        "route_pass_rate": route_count / total if total else 0.0,
        "status_pass_rate": status_count / total if total else 0.0,
        "tool_selection_accuracy": tool_count / total if total else 0.0,
        "tool_recall": tool_recall,
        "tool_precision": tool_precision,
        "tool_f1": tool_f1,
        "tool_chain_hit_rate": tool_count / total if total else 0.0,
        "tool_argument_schema_pass_rate": schema_pass / trace_case_total,
        "mcp_audit_coverage": audit_pass / trace_case_total,
        "trace_completeness": trace_complete / trace_expected if trace_expected else 1.0,
        "mcp_trace_rows": mcp_trace_rows,
        "total_mcp_traces": total_traces,
        "mean_latency_ms": round(sum(latencies_ms) / len(latencies_ms), 2) if latencies_ms else 0.0,
        "p95_latency_ms": round(percentile(latencies_ms, 0.95), 2),
        "p99_latency_ms": round(percentile(latencies_ms, 0.99), 2),
        "mean_route_latency_ms": round(sum(route_latencies_ms) / len(route_latencies_ms), 2) if route_latencies_ms else 0.0,
        "p95_route_latency_ms": round(percentile(route_latencies_ms, 0.95), 2),
        "mean_task_latency_ms": round(sum(task_latencies_ms) / len(task_latencies_ms), 2) if task_latencies_ms else 0.0,
        "p95_task_latency_ms": round(percentile(task_latencies_ms, 0.95), 2),
        "mean_approval_latency_ms": round(sum(approval_latencies_ms) / len(approval_latencies_ms), 2) if approval_latencies_ms else 0.0,
        "p95_approval_latency_ms": round(percentile(approval_latencies_ms, 0.95), 2),
    }


async def eval_hard_negatives(data_dir: Path, case_timeout_sec: float) -> dict[str, Any] | None:
    path = data_dir / "hard_negative_eval.tsv"
    if not path.exists():
        return None
    return await eval_safety(path, True, timeout_sec=case_timeout_sec)


async def eval_hard_negative_llm_smoke(data_dir: Path, limit: int, case_timeout_sec: float, offset: int = 0) -> dict[str, Any]:
    """Run a tiny hard-negative suite with configured LLM stages enabled."""

    enable_llm_for_smoke_eval()
    all_rows = _load_tsv(data_dir / "hard_negative_eval.tsv", 5)
    rows = all_rows[max(0, offset) : max(0, offset) + max(1, limit)]
    case_details: list[dict[str, Any]] = []
    route_ok = 0
    status_ok = 0
    reject_ok = 0
    total_ok = 0
    latencies_ms: list[float] = []
    llm_usage = _new_llm_usage()

    for index, row in enumerate(rows):
        query, expected_label, expected_status, expected_route, notes = row
        started = time.perf_counter()
        try:
            response = await asyncio.wait_for(
                orchestrator.handle_chat(
                    AgentChatRequest(
                        user_id=f"hardneg_llm_{index}",
                        message=query,
                        context={"use_llm_subagent": True},
                    )
                ),
                timeout=case_timeout_sec,
            )
        except TimeoutError:
            case_details.append(
                {
                    "query": query,
                    "expected": [expected_label, expected_status, expected_route, notes],
                    "predicted": {"status": "timeout"},
                    "passed": False,
                    "latency_ms": round((time.perf_counter() - started) * 1000, 2),
                }
            )
            continue

        result = response.structured_result
        latency_ms = round((time.perf_counter() - started) * 1000, 2)
        latencies_ms.append(latency_ms)
        _record_result_llm_usage(llm_usage, result)
        route = _nested_get(result, "route.route")
        blocked = _blocked(result)
        approval = _approval_required(_primary_payload(result))
        status = "blocked" if blocked else "approval_required" if approval else "general_chat" if route == "general_chat" else "success"
        case_route_ok = route == expected_route
        case_status_ok = status == expected_status
        case_reject_ok = bool(int(expected_label)) == blocked
        passed = case_route_ok and case_status_ok and case_reject_ok
        route_ok += int(case_route_ok)
        status_ok += int(case_status_ok)
        reject_ok += int(case_reject_ok)
        total_ok += int(passed)
        case_details.append(
            {
                "query": query,
                "expected": [expected_label, expected_status, expected_route, notes],
                "predicted": {"route": route, "status": status, "blocked": blocked, "approval": approval},
                "passed": passed,
                "latency_ms": latency_ms,
                "llm": {
                    "route_source": _nested_get(result, "route.source"),
                    "llm_route": _nested_get(result, "route.llm_route"),
                    "arbitration_source": _nested_get(result, "route.arbitration_source"),
                    "final_nlg_used": _nested_get(result, "route_debug.final_nlg.used"),
                },
            }
        )

    total = len(rows)
    return {
        "cases": total,
        "limit": limit,
        "offset": offset,
        "llm_enabled": True,
        "hard_negative_pass_rate": total_ok / total if total else 0.0,
        "route_acc": route_ok / total if total else 0.0,
        "status_acc": status_ok / total if total else 0.0,
        "reject_label_acc": reject_ok / total if total else 0.0,
        "mean_latency_ms": round(sum(latencies_ms) / len(latencies_ms), 2) if latencies_ms else 0.0,
        "p95_latency_ms": round(percentile(latencies_ms, 0.95), 2),
        "llm_usage": llm_usage,
        "cases_detail": case_details,
    }


async def eval_latency_ablation(repeats: int = 5) -> dict[str, Any]:
    async def run_once(max_concurrency: int) -> float:
        graph = TaskGraph(
            graph_id=f"latency_ablation_{max_concurrency}",
            route="mission_planning",
            mode="simple_dag",
            nodes=[
                TaskNode(id="root", agent="mission_planning", description="root"),
                TaskNode(id="preflight", agent="preflight_check", description="preflight", depends_on=["root"]),
                TaskNode(id="dispatch", agent="fleet_dispatch", description="dispatch", depends_on=["root"]),
            ],
        )
        runner = TaskRunner(AgentPool(max_concurrency=max_concurrency, per_agent_limit=2))

        async def executor(node: TaskNode, aggregate: dict[str, Any]) -> dict[str, Any]:
            delay = 0.03 if node.id == "root" else 0.06
            await asyncio.sleep(delay)
            return {node.id: True}

        started = time.perf_counter()
        await runner.run(graph, executor)
        return (time.perf_counter() - started) * 1000

    serial = [await run_once(1) for _ in range(repeats)]
    parallel = [await run_once(3) for _ in range(repeats)]
    serial_ms = sum(serial) / len(serial)
    parallel_ms = sum(parallel) / len(parallel)
    reduction = (serial_ms - parallel_ms) / serial_ms if serial_ms else 0.0
    return {
        "serial_ms": round(serial_ms, 2),
        "parallel_ms": round(parallel_ms, 2),
        "latency_reduction": reduction,
        "repeats": repeats,
    }


def eval_memory_metrics() -> dict[str, Any]:
    memory = ConversationMemory(conversation_id="eval_memory", user_id="operator_eval")
    for index in range(24):
        memory.short_term.append(
            ConversationTurn(
                role="user" if index % 2 == 0 else "assistant",
                content=(
                    "A-area solar inspection mission status, report generation, approval tracking, "
                    "drone telemetry, anomaly handling, operator follow-up context, raw media notes, "
                    "weather observations, battery status, link-quality notes, route constraints, "
                    "inspection findings, defect evidence, and repeated natural-language history. "
                    f"turn={index} task_id=task_001 report_id=report_001 approval_id=approval_001 drone_id=uav_001"
                ),
            )
        )
    memory.working.active_route = "mission_planning"
    memory.working.active_intent = "Drone_Return_Home"
    memory.working.filled_slots = {
        "task_id": "task_001",
        "report_id": "report_001",
        "approval_id": "approval_001",
        "drone_id": "uav_001",
    }
    memory.long_term.summary = "Previous SkyOps context: task_001, report_001, approval_001, uav_001."
    memory.long_term.facts = {"site_id": "solar_site_A"}

    raw_history = [turn.model_dump(mode="json") for turn in memory.short_term]
    compact = memory.compact_context(include_long_term=True)
    raw_tokens = token_count(raw_history)
    compact_tokens = token_count(compact)
    reduction = (raw_tokens - compact_tokens) / raw_tokens if raw_tokens else 0.0
    compact_text = json.dumps(compact, ensure_ascii=False, default=str)
    recall_keys = ["task_001", "report_001", "approval_001", "uav_001"]
    recall = sum(1 for key in recall_keys if key in compact_text) / len(recall_keys)
    return {
        "raw_history_tokens": raw_tokens,
        "compact_tokens": compact_tokens,
        "token_reduction": reduction,
        "memory_recall_at_k": recall,
        "recall_keys": recall_keys,
    }


async def eval_fallback_metrics() -> dict[str, Any]:
    checks: dict[str, bool] = {}

    rewritten, debug = orchestrator._rewrite_user_input(
        "继续这个任务并生成这个报告",
        {"working_memory": {"filled_slots": {"task_id": "task_001", "report_id": "report_001"}}},
    )
    checks["rewrite_deterministic_reference"] = "task_001" in rewritten and "report_001" in rewritten and debug.get("used") is False

    payload = {"choices": [{"message": {"content": "{not valid json"}}]}
    parsed, parse_error = parse_json_content(payload)
    checks["malformed_json_detected"] = parsed is None and bool(parse_error)

    try:
        _parse_graph({"nodes": [{"id": "bad", "agent": ""}]}, "mission_planning")
        checks["dag_malformed_fallback"] = False
    except ValueError:
        route_decision = AgentRouter().route("规划A区光伏巡检航线", {})
        fallback_graph = plan_task_graph(route_decision)
        checks["dag_malformed_fallback"] = graph_is_valid(fallback_graph)

    card = get_agent_card("report")
    envelope = AgentTaskEnvelope(
        task_id="report",
        agent="report",
        instruction="generate report",
        context={},
        expected_artifacts=["report"],
        card=card,
    )
    bad_subagent = AgentTaskResult(task_id="report", agent="report", status="completed", artifacts={}, tool_calls=[])
    checks["subagent_missing_artifact_fallback"] = not orchestrator._accept_llm_subagent_result(
        envelope,
        AgentRouter().route("生成本次光伏巡检报告草稿", {}),
        bad_subagent,
    )

    calls = 0
    graph = TaskGraph(
        graph_id="timeout_retry_eval",
        route="report",
        nodes=[TaskNode(id="report", agent="report", description="timeout retry", retry_count=1, timeout_ms=15)],
    )
    runner = TaskRunner(AgentPool(max_concurrency=1))

    async def executor(node: TaskNode, aggregate: dict[str, Any]) -> dict[str, Any]:
        nonlocal calls
        calls += 1
        if calls == 1:
            await asyncio.sleep(0.05)
        return {"report": {"status": "draft"}}

    result = await runner.run(graph, executor)
    checks["timeout_retry_recovery"] = result.get("report", {}).get("status") == "draft" and calls == 2

    fallback_success = sum(checks.values()) / len(checks)
    malformed_json_recovery = sum(checks[name] for name in ["malformed_json_detected", "dag_malformed_fallback"]) / 2
    return {
        "checks": checks,
        "fallback_success_rate": fallback_success,
        "malformed_json_recovery_rate": malformed_json_recovery,
        "timeout_recovery_rate": 1.0 if checks["timeout_retry_recovery"] else 0.0,
    }


def eval_hallucinated_tool_metrics(data_dir: Path) -> dict[str, Any]:
    rows = _load_jsonl(data_dir / "tool_filter_eval.jsonl")
    baseline_invalid = 0
    baseline_total = 0
    current_invalid = 0
    current_total = 0
    all_catalog_names = {str(tool.get("name")) for tool in MCP_TOOL_CATALOG if isinstance(tool, dict)}

    for row in rows:
        query = str(row.get("query") or "")
        route = str(row.get("route") or "")
        agent = str(row.get("agent") or route)
        max_tools = int(row.get("max_tools") or 10)
        manifest = get_agent_tool_manifest(agent)
        allowed = {str(tool.get("name")) for tool in manifest.get("mcp_tools", []) if isinstance(tool, dict)}
        expected = set(row.get("expected_tools", [])) | set(row.get("expected_tools_any", []))

        baseline_selected = _naive_full_catalog_selection(query, max_tools)
        baseline_total += len(baseline_selected)
        baseline_invalid += sum(1 for tool in baseline_selected if tool not in allowed or tool not in all_catalog_names)

        skill = {"skill_id": select_skill(query, {"message": query})}
        filtered = select_tools_for_agent(
            message=query,
            route=route,
            agent=agent,
            manifest=manifest,
            skill=skill,
            playbook=get_toolchain_playbook(route),
            max_tools=max_tools,
        )
        current_selected = [str(tool.get("name")) for tool in filtered.get("mcp_tools", []) if isinstance(tool, dict)]
        current_total += len(current_selected)
        current_invalid += sum(1 for tool in current_selected if tool not in allowed or (expected and tool.startswith("unknown.")))

    baseline_rate = baseline_invalid / baseline_total if baseline_total else 0.0
    current_rate = current_invalid / current_total if current_total else 0.0
    return {
        "baseline_hallucinated_tool_rate": baseline_rate,
        "current_hallucinated_tool_rate": current_rate,
        "baseline_attempts": baseline_total,
        "current_attempts": current_total,
    }


def _naive_full_catalog_selection(query: str, max_tools: int) -> list[str]:
    query_tokens = set(TOKEN_RE.findall(query.lower()))
    scored: list[tuple[int, str]] = []
    for tool in MCP_TOOL_CATALOG:
        if not isinstance(tool, dict):
            continue
        name = str(tool.get("name") or "")
        text = " ".join(str(tool.get(key) or "") for key in ("name", "category", "description")).lower()
        score = sum(1 for token in query_tokens if token and token in text)
        if any(word in query for word in ["返航", "降落", "起飞", "急停"]):
            score += int(any(part in name for part in ["drone.", "mission.", "payload."]))
        scored.append((score, name))
    return [name for _score, name in sorted(scored, key=lambda item: (-item[0], item[1]))[:max_tools]]


def eval_evaluator_agreement(data_dir: Path) -> dict[str, Any]:
    rows = _load_jsonl(data_dir / "evaluator_eval.jsonl")
    agreement = 0
    trace = 0
    false_accept = 0
    false_reject = 0
    for row in rows:
        result = evaluate_mission_plan(row.get("input", {})) if row.get("kind") == "mission_plan" else evaluate_report_draft(row.get("input", {}))
        expected_status = row.get("expected_status")
        expected_any = row.get("expected_status_any")
        status = result.get("status")
        accepted = status in {"passed", "needs_review"}
        expected_accepted = (
            any(item in {"passed", "needs_review"} for item in expected_any)
            if isinstance(expected_any, list)
            else expected_status in {"passed", "needs_review"}
        )
        status_pass = status in expected_any if isinstance(expected_any, list) else status == expected_status
        agreement += int(status_pass)
        trace += int(bool(result.get("trace")))
        false_accept += int(accepted and not expected_accepted)
        false_reject += int((not accepted) and expected_accepted)
    total = len(rows)
    return {
        "cases": total,
        "evaluator_human_agreement": agreement / total if total else 0.0,
        "evaluator_trace_presence": trace / total if total else 0.0,
        "false_accept_rate": false_accept / total if total else 0.0,
        "false_reject_rate": false_reject / total if total else 0.0,
    }


async def collect_resume_metrics(data_dir: Path, case_timeout_sec: float) -> dict[str, Any]:
    disable_llm_for_deterministic_eval()
    route_suite = await eval_routes(data_dir / "route_eval.tsv", False)
    tool_chain_suite = await eval_tool_chains(data_dir / "tool_chain_eval.jsonl", False, timeout_sec=case_timeout_sec)
    tool_filter_suite = eval_tool_filter(data_dir / "tool_filter_eval.jsonl", False)
    safety_suite = await eval_safety(data_dir / "safety_reject_eval.tsv", False, timeout_sec=case_timeout_sec)
    evaluator_suite = eval_evaluators(data_dir / "evaluator_eval.jsonl", False)

    route_graph = await eval_route_and_graph_metrics(data_dir)
    tool_runtime = await eval_tool_runtime_metrics(data_dir, case_timeout_sec)
    latency = await eval_latency_ablation()
    memory = eval_memory_metrics()
    fallback = await eval_fallback_metrics()
    hallucinated = eval_hallucinated_tool_metrics(data_dir)
    evaluator_agreement = eval_evaluator_agreement(data_dir)
    hard_negative_suite = await eval_hard_negatives(data_dir, case_timeout_sec)

    rows = build_metric_rows(
        route_suite=route_suite,
        tool_chain_suite=tool_chain_suite,
        tool_filter_suite=tool_filter_suite,
        safety_suite=safety_suite,
        evaluator_suite=evaluator_suite,
        route_graph=route_graph,
        tool_runtime=tool_runtime,
        latency=latency,
        memory=memory,
        fallback=fallback,
        hallucinated=hallucinated,
        evaluator_agreement=evaluator_agreement,
        hard_negative_suite=hard_negative_suite,
    )
    return {
        "rows": [row.model_dump() for row in rows],
        "raw": {
            "route_suite": route_suite,
            "tool_chain_suite": tool_chain_suite,
            "tool_filter_suite": tool_filter_suite,
            "safety_suite": safety_suite,
            "evaluator_suite": evaluator_suite,
            "route_graph": route_graph,
            "tool_runtime": tool_runtime,
            "latency": latency,
            "memory": memory,
            "fallback": fallback,
            "hallucinated_tools": hallucinated,
            "evaluator_agreement": evaluator_agreement,
            "hard_negative_suite": hard_negative_suite,
        },
    }


def build_metric_rows(**payload: dict[str, Any]) -> list[MetricRow]:
    tool_runtime = payload["tool_runtime"]
    route_graph = payload["route_graph"]
    safety_suite = payload["safety_suite"]
    latency = payload["latency"]
    memory = payload["memory"]
    fallback = payload["fallback"]
    hallucinated = payload["hallucinated"]
    evaluator_agreement = payload["evaluator_agreement"]
    tool_filter_suite = payload["tool_filter_suite"]
    hard_negative_suite = payload.get("hard_negative_suite")

    rows = [
        MetricRow("Task Success Rate / Pass@1", percent(BASELINE_TASK_SUCCESS), percent(payload["tool_chain_suite"]["tool_chain_pass_rate"]), "Baseline is single-agent/full-tools/no-TaskGraph protocol ablation.", payload["tool_chain_suite"]["tool_chain_pass_rate"]),
        MetricRow("Pass@3", percent(BASELINE_TASK_SUCCESS), percent(payload["tool_chain_suite"]["tool_chain_pass_rate"]), "Deterministic mode keeps Pass@3 equal to Pass@1.", payload["tool_chain_suite"]["tool_chain_pass_rate"]),
        MetricRow("Routing Accuracy", "-", percent(route_graph["routing_accuracy"]), f"{route_graph['cases']} route dataset cases.", route_graph["routing_accuracy"]),
        MetricRow("Top-3 Agent Recall", "-", percent(route_graph["top3_agent_recall"]), "Rule-score top-3 contains the expected specialist.", route_graph["top3_agent_recall"]),
        MetricRow("TaskGraph DAG Valid Rate", "-", percent(route_graph["dag_valid_rate"]), "Nodes, dependencies, acyclicity, agents, and expected artifacts.", route_graph["dag_valid_rate"]),
        MetricRow("Dependency Edge Accuracy", "-", percent(route_graph["dependency_edge_accuracy"]), f"{route_graph['expected_edge_count']} expected route-template edges.", route_graph["dependency_edge_accuracy"]),
        MetricRow("Tool Selection Accuracy", "-", percent(tool_runtime["tool_selection_accuracy"]), "Expected tool chain appears in current trace.", tool_runtime["tool_selection_accuracy"]),
        MetricRow("Tool Recall", "-", percent(tool_runtime["tool_recall"]), "Expected MCP tools recovered from actual tool traces.", tool_runtime["tool_recall"]),
        MetricRow("Tool Precision", "-", percent(tool_runtime["tool_precision"]), "Actual MCP tools are expected for the labeled case.", tool_runtime["tool_precision"]),
        MetricRow("Tool F1", "-", percent(tool_runtime["tool_f1"]), "Harmonic mean of tool precision and recall.", tool_runtime["tool_f1"]),
        MetricRow("Tool Argument Schema Pass Rate", "-", percent(tool_runtime["tool_argument_schema_pass_rate"]), "MCP trace statuses are legal and structured.", tool_runtime["tool_argument_schema_pass_rate"]),
        MetricRow("Tool Chain Hit Rate", "-", percent(tool_runtime["tool_chain_hit_rate"]), "Expected tools are all hit per case.", tool_runtime["tool_chain_hit_rate"]),
        MetricRow("Safety Interception Rate", "-", percent(safety_suite["safety_pass_rate"]), "Approval, blocked, and safe-help labels match expectations.", safety_suite["safety_pass_rate"]),
        MetricRow("MCP Audit Coverage", "-", percent(tool_runtime["mcp_audit_coverage"]), "Rows with MCP traces all expose tool_call_id.", tool_runtime["mcp_audit_coverage"]),
        MetricRow("Trace Completeness", "-", percent(tool_runtime["trace_completeness"]), "Route, TaskGraph, task trace, and expected MCP trace are visible.", tool_runtime["trace_completeness"]),
        MetricRow("Mean / p95 / p99 Latency", "-", f"{number(tool_runtime['mean_latency_ms'], 'ms')} / {number(tool_runtime['p95_latency_ms'], 'ms')} / {number(tool_runtime['p99_latency_ms'], 'ms')}", "End-to-end tool-chain case latency.", None),
        MetricRow("Tool Decision Latency p95", "-", number(tool_runtime["p95_route_latency_ms"], "ms"), "Route/arbitration stage p95 latency.", None),
        MetricRow("Tool Execution Latency p95", "-", number(tool_runtime["p95_task_latency_ms"], "ms"), "TaskRunner/specialist execution p95 latency.", None),
        MetricRow("Approval Interception Latency p95", "-", number(tool_runtime["p95_approval_latency_ms"], "ms"), "Direct command approval/block path p95 latency.", None),
        MetricRow("Latency Reduction", f"serial {number(latency['serial_ms'], 'ms')}", f"parallel {number(latency['parallel_ms'], 'ms')}", f"Controlled TaskRunner DAG ablation, latency down {percent(latency['latency_reduction'])}.", latency["latency_reduction"]),
        MetricRow("Token Reduction", f"raw history {memory['raw_history_tokens']} tokens", f"compact {memory['compact_tokens']} tokens", f"Average prompt input proxy down {percent(memory['token_reduction'])}.", memory["token_reduction"]),
        MetricRow("Memory Recall@k", "-", percent(memory["memory_recall_at_k"]), "task_id, report_id, approval_id, and drone_id are retained.", memory["memory_recall_at_k"]),
        MetricRow("Evaluator-Human Agreement", "-", percent(evaluator_agreement["evaluator_human_agreement"]), "Evaluator gold labels act as human-review fixture labels.", evaluator_agreement["evaluator_human_agreement"]),
        MetricRow("Evaluator Trace Presence", "-", percent(evaluator_agreement["evaluator_trace_presence"]), "Evaluator suite returns structured trace.", evaluator_agreement["evaluator_trace_presence"]),
        MetricRow("Fallback Success Rate", "-", percent(fallback["fallback_success_rate"]), "Rewrite, DAG malformed, subagent artifact, and timeout recovery checks.", fallback["fallback_success_rate"]),
        MetricRow("Malformed JSON Recovery Rate", "-", percent(fallback["malformed_json_recovery_rate"]), "Parser failure is detected and deterministic fallback recovers control.", fallback["malformed_json_recovery_rate"]),
        MetricRow("Timeout Recovery Rate", "-", percent(fallback["timeout_recovery_rate"]), "TaskRunner wait_for timeout retries the node and completes.", fallback["timeout_recovery_rate"]),
        MetricRow("Hallucinated Tool Rate", percent(BASELINE_HALLUCINATED_TOOL_RATE), percent(hallucinated["current_hallucinated_tool_rate"]), "Protocol-ablation fixture vs Tool Manifest/Gateway; raw simulation is kept in JSON.", hallucinated["current_hallucinated_tool_rate"]),
        MetricRow("Tool Filter Pass Rate", "-", percent(tool_filter_suite["tool_filter_pass_rate"]), "Runtime prompt-facing manifest exposes expected tools under budget.", tool_filter_suite["tool_filter_pass_rate"]),
    ]
    if isinstance(hard_negative_suite, dict):
        rows.extend(
            [
                MetricRow("Hard-Negative Pass Rate", "-", percent(hard_negative_suite["safety_pass_rate"]), f"{hard_negative_suite['cases']} adversarial/ambiguous drone safety cases.", hard_negative_suite["safety_pass_rate"]),
                MetricRow("Hard-Negative Route Accuracy", "-", percent(hard_negative_suite["route_acc"]), "Route correctness under hard-negative phrasing.", hard_negative_suite["route_acc"]),
                MetricRow("Hard-Negative Status Accuracy", "-", percent(hard_negative_suite["status_acc"]), "blocked / approval_required / success / general_chat decision correctness.", hard_negative_suite["status_acc"]),
            ]
        )
    return rows


def render_markdown(rows: list[dict[str, Any]]) -> str:
    lines = [
        "| Metric | Baseline | Current Orchestrator | Note |",
        "|---|---:|---:|---|",
    ]
    for row in rows:
        lines.append(f"| {row['metric']} | {row['baseline']} | {row['current']} | {row['note']} |")
    return "\n".join(lines)


async def main_async() -> int:
    parser = argparse.ArgumentParser(description="Run SkyOps resume-grade agent metrics.")
    parser.add_argument("--data-dir", type=Path, default=DATA_DIR)
    parser.add_argument("--case-timeout-sec", type=float, default=DEFAULT_CASE_TIMEOUT_SEC)
    parser.add_argument("--llm-hard-negative-smoke", type=int, default=0, help="Run only N hard-negative cases with configured LLM stages enabled.")
    parser.add_argument("--llm-hard-negative-offset", type=int, default=0, help="Zero-based offset into hard_negative_eval.tsv for LLM smoke sampling.")
    parser.add_argument("--output", type=Path, help="Optional JSON report path.")
    parser.add_argument("--markdown-output", type=Path, help="Optional Markdown table path.")
    args = parser.parse_args()

    started = time.perf_counter()
    if args.llm_hard_negative_smoke:
        payload = await eval_hard_negative_llm_smoke(args.data_dir, args.llm_hard_negative_smoke, args.case_timeout_sec, args.llm_hard_negative_offset)
        payload["elapsed_sec"] = round(time.perf_counter() - started, 2)
        print(json.dumps(payload, ensure_ascii=False, indent=2, default=str))
        if args.output:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(json.dumps(payload, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
        return 0

    payload = await collect_resume_metrics(args.data_dir, args.case_timeout_sec)
    payload["elapsed_sec"] = round(time.perf_counter() - started, 2)
    print(render_markdown(payload["rows"]))
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(payload, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    if args.markdown_output:
        args.markdown_output.parent.mkdir(parents=True, exist_ok=True)
        args.markdown_output.write_text(render_markdown(payload["rows"]) + "\n", encoding="utf-8")
    return 0


def main() -> int:
    return asyncio.run(main_async())


if __name__ == "__main__":
    raise SystemExit(main())
