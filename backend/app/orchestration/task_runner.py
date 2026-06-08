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
