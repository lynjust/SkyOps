"""Concurrency-limited agent execution pool for SkyOps orchestration."""

from __future__ import annotations

import asyncio
import time
from collections.abc import Awaitable, Callable
from typing import Any

from app.orchestration.task_graph import TaskNode

AgentExecutor = Callable[[TaskNode, dict[str, Any]], Awaitable[dict[str, Any]]]


class AgentPool:
    """Run specialist agents with per-agent and global concurrency limits."""

    def __init__(self, *, max_concurrency: int = 4, per_agent_limit: int = 2) -> None:
        self._global_semaphore = asyncio.Semaphore(max_concurrency)
        self._per_agent_limit = per_agent_limit
        self._agent_semaphores: dict[str, asyncio.Semaphore] = {}

    async def run(
        self,
        node: TaskNode,
        aggregate: dict[str, Any],
        executor: AgentExecutor,
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        """Execute one task node and return result plus trace metadata."""

        semaphore = self._agent_semaphores.setdefault(node.agent, asyncio.Semaphore(self._per_agent_limit))
        started = time.perf_counter()
        async with self._global_semaphore, semaphore:
            result = await self._run_with_timeout(node, aggregate, executor)
        trace = {
            "node_id": node.id,
            "agent": node.agent,
            "task_kind": node.task_kind,
            "duration_ms": round((time.perf_counter() - started) * 1000, 2),
            "result_keys": sorted(result.keys()),
            "input_artifacts": node.input_artifacts,
            "output_artifacts": node.output_artifacts,
            "agent_card": {
                "name": node.agent_card.get("name"),
                "max_permission_level": node.agent_card.get("max_permission_level"),
            }
            if isinstance(node.agent_card, dict)
            else {},
        }
        subagent_trace = result.get("_subagent_trace")
        if isinstance(subagent_trace, list):
            trace["subagent_trace"] = subagent_trace
        return result, trace

    async def _run_with_timeout(
        self,
        node: TaskNode,
        aggregate: dict[str, Any],
        executor: AgentExecutor,
    ) -> dict[str, Any]:
        operation = executor(node, aggregate)
        if node.timeout_ms is None:
            return await operation
        return await asyncio.wait_for(operation, timeout=node.timeout_ms / 1000)
