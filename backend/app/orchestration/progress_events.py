"""SSE progress event builders for SkyOps orchestration."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def progress_event(stage: str, status: str, message: str, data: dict[str, Any] | None = None) -> dict[str, Any]:
    return {
        "type": "progress",
        "stage": stage,
        "status": status,
        "message": message,
        "data": data or {},
        "timestamp": _now(),
    }


def arbitration_event(arbitration: dict[str, Any]) -> dict[str, Any]:
    return progress_event("arbitration", "complete", "Arbitration decision completed.", arbitration)


def route_event(route: dict[str, Any]) -> dict[str, Any]:
    return progress_event("route", "complete", "Specialist route selected.", route)


def task_graph_event(task_graph: dict[str, Any]) -> dict[str, Any]:
    return progress_event("task_graph", "complete", "Route-specific TaskGraph planned.", task_graph)


def task_start_event(task: dict[str, Any]) -> dict[str, Any]:
    return {"type": "task_start", "task": task, "timestamp": _now()}


def task_complete_event(task: dict[str, Any], result_keys: list[str], duration_ms: float) -> dict[str, Any]:
    return {
        "type": "task_complete",
        "task": task,
        "result_keys": result_keys,
        "duration_ms": duration_ms,
        "timestamp": _now(),
    }


def task_failed_event(task: dict[str, Any], error: str, duration_ms: float, attempt: int) -> dict[str, Any]:
    return {
        "type": "task_failed",
        "task": task,
        "error": error,
        "duration_ms": duration_ms,
        "attempt": attempt,
        "timestamp": _now(),
    }


def trace_event(span: str, status: str, data: dict[str, Any] | None = None) -> dict[str, Any]:
    return {
        "type": "trace",
        "span": span,
        "status": status,
        "data": data or {},
        "timestamp": _now(),
    }


def nlg_event(status: str, data: dict[str, Any] | None = None) -> dict[str, Any]:
    return progress_event("final_nlg", status, "Final NLG synthesis.", data)
