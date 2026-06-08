"""Sanitized trace export for debugging and incident review."""

from __future__ import annotations

from typing import Any

SENSITIVE_KEYS = {"api_key", "authorization", "secret", "token", "password", "raw_chain_of_thought", "hidden_prompt"}


def sanitize_trace(value: Any) -> Any:
    """Remove secrets and hidden reasoning from a nested trace payload."""

    if isinstance(value, dict):
        cleaned: dict[str, Any] = {}
        for key, item in value.items():
            lowered = str(key).lower()
            if lowered in SENSITIVE_KEYS or any(marker in lowered for marker in ["api_key", "authorization", "secret", "token", "password"]):
                cleaned[key] = "[redacted]"
            elif lowered in {"messages", "prompt", "system_prompt"}:
                cleaned[key] = "[redacted_prompt]"
            else:
                cleaned[key] = sanitize_trace(item)
        return cleaned
    if isinstance(value, list):
        return [sanitize_trace(item) for item in value]
    return value


def export_trace_payload(structured_result: dict[str, Any]) -> dict[str, Any]:
    """Return the trace fields useful for reproducing a request."""

    return sanitize_trace(
        {
            "route": structured_result.get("route"),
            "orchestration": structured_result.get("orchestration"),
            "prompt_chain": structured_result.get("prompt_chain"),
            "agent_result": structured_result.get("agent_result"),
            "debug": structured_result.get("debug") or structured_result.get("route_debug"),
            "memory": structured_result.get("memory"),
        }
    )
