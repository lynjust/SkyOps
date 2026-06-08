"""Dependency-aware task queue for SkyOps task graphs."""

from __future__ import annotations

from app.orchestration.task_graph import TaskGraph, TaskNode


class TaskQueue:
    """Track ready, pending, completed, failed, and skipped task nodes."""

    def __init__(self, graph: TaskGraph) -> None:
        self.graph = graph
        self.pending: dict[str, TaskNode] = {node.id: node for node in graph.nodes}
        self.completed: set[str] = set()
        self.failed: set[str] = set()
        self.skipped: set[str] = set()

    def has_pending(self) -> bool:
        return bool(self.pending)

    def ready_batch(self) -> list[TaskNode]:
        ready = [node for node in self.pending.values() if all(dependency in self.completed for dependency in node.depends_on)]
        for node in ready:
            self.pending.pop(node.id, None)
        return ready

    def mark_completed(self, node: TaskNode) -> None:
        self.completed.add(node.id)

    def mark_failed(self, node: TaskNode) -> None:
        self.failed.add(node.id)

    def skip_blocked(self) -> None:
        for node in self.pending.values():
            node.status = "skipped"
            self.skipped.add(node.id)
        self.pending.clear()

    def should_skip_blocked(self) -> bool:
        return bool(self.failed) and self.graph.failure_policy == "continue"

    def unresolved_ids(self) -> list[str]:
        return list(self.pending)
