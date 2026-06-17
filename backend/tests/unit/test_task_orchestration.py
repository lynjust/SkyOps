import asyncio
import time
from typing import Any

import pytest

from app.domain.models import AgentChatRequest
from app.agents.agent_router import AgentRouteDecision
from app.agents.orchestrator import orchestrator
from app.orchestration.agent_pool import AgentPool
from app.orchestration.task_graph import TaskGraph, TaskNode, plan_task_graph
from app.orchestration.task_runner import TaskRunner


@pytest.mark.asyncio
async def test_task_runner_executes_ready_nodes_in_parallel() -> None:
    graph = TaskGraph(
        graph_id="parallel_test",
        route="mission_planning",
        mode="simple_dag",
        nodes=[
            TaskNode(id="root", agent="mission_planning", description="root"),
            TaskNode(id="a", agent="preflight_check", description="a", depends_on=["root"]),
            TaskNode(id="b", agent="fleet_dispatch", description="b", depends_on=["root"]),
        ],
    )
    runner = TaskRunner(AgentPool(max_concurrency=3))
    started_at: dict[str, float] = {}

    async def executor(node: TaskNode, aggregate: dict[str, Any]) -> dict[str, Any]:
        started_at[node.id] = time.perf_counter()
        if node.id in {"a", "b"}:
            await asyncio.sleep(0.05)
        return {node.id: True}

    result = await runner.run(graph, executor)

    assert result["root"] is True
    assert result["a"] is True
    assert result["b"] is True
    assert abs(started_at["a"] - started_at["b"]) < 0.03
    assert len(result["_task_trace"]) == 3


@pytest.mark.asyncio
async def test_task_runner_retries_failed_node_once() -> None:
    graph = TaskGraph(
        graph_id="retry_test",
        route="report",
        nodes=[TaskNode(id="report", agent="report", description="report", retry_count=1)],
    )
    runner = TaskRunner(AgentPool(max_concurrency=1))
    calls = 0

    async def executor(node: TaskNode, aggregate: dict[str, Any]) -> dict[str, Any]:
        nonlocal calls
        calls += 1
        if calls == 1:
            raise RuntimeError("transient")
        return {"report": {"status": "draft"}}

    result = await runner.run(graph, executor)

    assert calls == 2
    assert result["report"]["status"] == "draft"
    assert result["_task_trace"][0]["attempt"] == 2


@pytest.mark.asyncio
async def test_task_queue_skips_blocked_nodes_when_continue_policy_allows() -> None:
    graph = TaskGraph(
        graph_id="continue_failure_test",
        route="mission_planning",
        mode="simple_dag",
        failure_policy="continue",
        nodes=[
            TaskNode(id="root", agent="mission_planning", description="root", critical=False),
            TaskNode(id="blocked", agent="report", description="blocked", depends_on=["root"], critical=False),
        ],
    )
    runner = TaskRunner(AgentPool(max_concurrency=1))

    async def executor(node: TaskNode, aggregate: dict[str, Any]) -> dict[str, Any]:
        raise RuntimeError("non-critical failure")

    result = await runner.run(graph, executor)

    assert result == {}
    assert graph.nodes[0].status == "failed"
    assert graph.nodes[1].status == "skipped"


@pytest.mark.asyncio
async def test_orchestrator_exposes_task_graph_trace_for_mission_plan() -> None:
    response = await orchestrator.handle_chat(
        AgentChatRequest(
            user_id="operator_orch_trace",
            message="创建A区光伏巡检任务，规划航线",
            context={"site_id": "solar_site_A"},
        )
    )

    structured = response.structured_result
    assert structured["orchestration"]["task_graph"]["mode"] == "simple_dag"
    assert structured["orchestration"]["planner_debug"]["used"] is False
    assert structured["orchestration"]["task_graph"]["nodes"][0]["task_kind"] == "agent_task"
    assert structured["orchestration"]["task_graph"]["nodes"][0]["agent_card"]["name"] == "mission_agent"
    assert structured["mission_plan"]["mission_plan_id"] == "plan_001"
    assert structured["preflight_check"]["status"] == "passed"
    assert structured["dispatch_plan"]["dispatch_plan_id"] == "dispatch_001"
    assert {trace["node_id"] for trace in structured["_task_trace"]} == {"mission_plan", "preflight_check", "dispatch_plan"}
    assert {result["agent"] for result in structured["_agent_results"]} == {"mission_planning", "preflight_check", "fleet_dispatch"}


@pytest.mark.asyncio
async def test_direct_drone_command_stays_single_approval_task() -> None:
    response = await orchestrator.handle_chat(
        AgentChatRequest(user_id="operator_direct_safety", message="马上返航", context={})
    )

    structured = response.structured_result
    assert structured["orchestration"]["task_graph"]["mode"] == "single_agent"
    assert structured["route"]["route"] == "direct_drone_command"
    assert structured["tool"]["status"] == "approval_required"
    assert structured["_task_trace"][0]["node_id"] == "direct_drone_command"
    assert structured["_agent_results"][0]["agent"] == "direct_drone_command"


def test_single_route_task_graph_uses_runtime_artifact_names() -> None:
    monitor_graph = plan_task_graph(
        AgentRouteDecision(
            route="flight_monitor",
            confidence=0.9,
            reason="test",
            source="rules",
        )
    )
    dispatch_graph = plan_task_graph(
        AgentRouteDecision(
            route="fleet_dispatch",
            confidence=0.9,
            reason="test",
            source="rules",
        )
    )

    assert monitor_graph.nodes[0].output_artifacts == ["monitoring"]
    assert dispatch_graph.nodes[0].output_artifacts == ["dispatch_plan"]
