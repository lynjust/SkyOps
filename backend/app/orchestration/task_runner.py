"""Task graph runner used by the SkyOps orchestrator."""

from __future__ import annotations

import asyncio
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from app.orchestration.agent_pool import AgentPool
from app.orchestration.progress_events import task_complete_event, task_failed_event, task_start_event, trace_event
from app.orchestration.task_graph import TaskGraph, TaskNode
from app.orchestration.task_queue import TaskQueue

TaskExecutor = Callable[[TaskNode, dict[str, Any]], Awaitable[dict[str, Any]]]


@dataclass(frozen=True)
class TaskRunnerUpdate:
    event: dict[str, Any]
    final_result: dict[str, Any] | None = None


class TaskRunner:
    """Runs a small DAG while emitting structured task progress events."""

    def __init__(self, agent_pool: AgentPool | None = None) -> None:
        self.agent_pool = agent_pool or AgentPool()

    async def run(self, graph: TaskGraph, executor: TaskExecutor) -> dict[str, Any]:
        result: dict[str, Any] = {}
        async for update in self.stream(graph, executor):
            if update.final_result is not None:
                result = update.final_result
        return result

    async def stream(self, graph: TaskGraph, executor: TaskExecutor) -> AsyncIterator[TaskRunnerUpdate]:
        aggregate: dict[str, Any] = {}
        queue = TaskQueue(graph)

        while queue.has_pending():
            ready = queue.ready_batch()
            if not ready:
                blocked = queue.unresolved_ids()
                if queue.should_skip_blocked():
                    queue.skip_blocked()
                    break
                raise RuntimeError(f"Task graph has unresolved dependencies: {blocked}")

            for node in ready:
                node.status = "running"
                yield TaskRunnerUpdate(task_start_event(node.model_dump()))

            results = await asyncio.gather(
                *(self._run_node_with_retries(node, dict(aggregate), executor) for node in ready),
                return_exceptions=True,
            )

            for node, result in zip(ready, results, strict=True):
                if isinstance(result, Exception):
                    node.status = "failed"
                    queue.mark_failed(node)
                    duration_ms = 0.0
                    if hasattr(result, "duration_ms"):
                        duration_ms = getattr(result, "duration_ms")
                    yield TaskRunnerUpdate(task_failed_event(node.model_dump(), str(result), duration_ms, node.retry_count + 1))
                    if node.critical or graph.failure_policy == "fail_fast":
                        raise result
                    continue

                partial, trace = result
                node.status = "completed"
                if partial:
                    agent_results = partial.pop("_agent_results", None)
                    aggregate.update(partial)
                    tool_traces = self._collect_tool_traces(partial)
                    if isinstance(agent_results, list):
                        tool_traces.extend(self._collect_tool_traces(agent_results))
                    self._merge_tool_traces(aggregate, tool_traces)
                    if isinstance(agent_results, list):
                        aggregate.setdefault("_agent_results", []).extend(agent_results)
                    aggregate.setdefault("_task_trace", []).append(trace)
                queue.mark_completed(node)
                duration_ms = float(trace.get("duration_ms", 0.0))
                yield TaskRunnerUpdate(trace_event("agent_pool.run", "complete", trace))
                yield TaskRunnerUpdate(task_complete_event(node.model_dump(), sorted(partial.keys()), duration_ms))

        yield TaskRunnerUpdate(
            {
                "type": "task_graph_complete",
                "task_graph": graph.model_dump(),
                "result_keys": sorted(aggregate.keys()),
                "completed": sorted(queue.completed),
                "failed": sorted(queue.failed),
                "skipped": sorted(queue.skipped),
            },
            final_result=aggregate,
        )

    async def _run_node_with_retries(
        self,
        node: TaskNode,
        aggregate: dict[str, Any],
        executor: TaskExecutor,
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        attempts = node.retry_count + 1
        last_error: Exception | None = None
        started = time.perf_counter()
        for attempt in range(1, attempts + 1):
            try:
                partial, trace = await self.agent_pool.run(node, aggregate, executor)
                trace["attempt"] = attempt
                return partial, trace
            except Exception as exc:
                last_error = exc
                if attempt >= attempts:
                    setattr(exc, "duration_ms", round((time.perf_counter() - started) * 1000, 2))
                    raise
                await asyncio.sleep(0)
        raise RuntimeError("Task node failed without an exception.") from last_error

    def _collect_tool_traces(self, value: Any) -> list[dict[str, Any]]:
        """Find MCP traces anywhere inside a node result.

        English: specialist agents may place ``_tool_trace`` inside their main
        artifact, while LLM subchains may wrap artifacts one level deeper. The
        runner centralizes extraction so final outputs always keep a stable
        top-level trace for evaluators and dashboards.
        中文：不同 Agent 返回 artifact 的层级可能不同，这里统一递归抽取
        ``_tool_trace``，避免 LLM 子链路或嵌套结构导致工具调用记录丢失。
        """

        traces: list[dict[str, Any]] = []
        if isinstance(value, dict):
            trace_value = value.get("_tool_trace")
            if isinstance(trace_value, dict):
                traces.append(trace_value)
            elif isinstance(trace_value, list):
                traces.extend(item for item in trace_value if isinstance(item, dict))
            for item in value.values():
                traces.extend(self._collect_tool_traces(item))
        elif isinstance(value, list):
            for item in value:
                traces.extend(self._collect_tool_traces(item))
        return traces

    def _merge_tool_traces(self, aggregate: dict[str, Any], traces: list[dict[str, Any]]) -> None:
        """Append traces to ``_mcp_tool_trace`` without duplicating tool calls."""

        if not traces:
            return
        existing = aggregate.setdefault("_mcp_tool_trace", [])
        if not isinstance(existing, list):
            aggregate["_mcp_tool_trace"] = []
            existing = aggregate["_mcp_tool_trace"]
        seen = {
            str(item.get("tool_call_id") or item.get("tool_name"))
            for item in existing
            if isinstance(item, dict) and (item.get("tool_call_id") or item.get("tool_name"))
        }
        for trace in traces:
            key = str(trace.get("tool_call_id") or trace.get("tool_name"))
            if key and key in seen:
                continue
            existing.append(trace)
            if key:
                seen.add(key)
