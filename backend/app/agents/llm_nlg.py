# -*- coding: utf-8 -*-
"""OpenAI-compatible LLM helpers for final SkyOps responses.

English interview note:
- Routing, tool execution, approvals, and blocking decisions are already done
  before this module runs.
- This module only turns structured results into a concise user-facing answer.
- If NLG fails, SkyOps returns the deterministic fallback message from the
  orchestrator, so safety behavior is not dependent on model availability.

中文说明：
- 这里不是决策层，只负责把结构化结果组织成用户可读回复。
- 路由、工具调用、审批、阻断都已经在前面完成。
- LLM 失败时返回确定性 fallback，不影响安全边界。
"""

from __future__ import annotations

import json
import logging
import os
import time
from collections.abc import Iterator
from typing import Any
from urllib import request as urllib_request
from urllib.error import HTTPError, URLError

from app.config import load_settings
from app.llm_client import auth_header_value, chat_completion, chat_completions_endpoint, message_content
from app.prompts.skyops_prompts import NLG_PROMPT_TEMPLATE, SKYOPS_SAFETY_BOUNDARY

logger = logging.getLogger("skyops.llm_nlg")


def _candidate_endpoints(base_url: str) -> list[str]:
    """Normalize a configured OpenAI-compatible base URL to chat completions."""

    return [chat_completions_endpoint(base_url)]


def _build_nlg_body(query: str, tool_response: dict[str, Any], *, stream: bool) -> dict[str, Any]:
    """Build the final-response prompt from the user query and tool result."""

    settings = load_settings()
    prompt = NLG_PROMPT_TEMPLATE.format(
        safety_boundary=SKYOPS_SAFETY_BOUNDARY,
        query=query,
        tool_response=json.dumps(tool_response, ensure_ascii=False, default=str)[:6000],
    )
    return {
        "model": settings.llm.model_id,
        "messages": [
            {"role": "system", "content": "You are SkyOps final-response NLG. Answer in concise Chinese unless the user used English."},
            {"role": "user", "content": prompt},
        ],
        "temperature": 0.2,
        "stream": stream,
    }


def _extract_stream_delta(payload: dict[str, Any]) -> str:
    """Extract a text token from a streaming or non-streaming response shape."""

    choices = payload.get("choices") or []
    if not choices:
        return ""
    delta = choices[0].get("delta") or {}
    content = delta.get("content")
    if isinstance(content, str):
        return content
    message = choices[0].get("message") or {}
    content = message.get("content")
    return content if isinstance(content, str) else ""


def stream_final_response(query: str, tool_response: dict[str, Any], fallback: str, timeout: float = 90.0) -> Iterator[dict[str, Any]]:
    """Stream final NLG chunks from an OpenAI-compatible chat-completions API."""

    if os.getenv("SKYOPS_DISABLE_NLG_LLM", "false").lower() in {"1", "true", "yes", "on"}:
        yield {"type": "token", "content": fallback}
        yield {"type": "done", "message": fallback, "debug": {"used": False, "reason": "disabled_by_env", "stream": True}}
        return

    settings = load_settings()
    if not settings.llm.api_key or not settings.llm.base_url:
        yield {"type": "token", "content": fallback}
        yield {"type": "done", "message": fallback, "debug": {"used": False, "reason": "llm_not_configured"}}
        return

    body = _build_nlg_body(query, tool_response, stream=True)
    headers = {"Authorization": auth_header_value(settings.llm.api_key), "Content-Type": "application/json"}
    started = time.time()
    last_error = ""
    for endpoint in _candidate_endpoints(settings.llm.base_url):
        message_parts: list[str] = []
        req = urllib_request.Request(endpoint, data=json.dumps(body, ensure_ascii=False).encode("utf-8"), headers=headers, method="POST")
        try:
            with urllib_request.urlopen(req, timeout=timeout) as response:
                for raw_line in response:
                    line = raw_line.decode("utf-8", errors="replace").strip()
                    if not line or not line.startswith("data:"):
                        continue
                    data = line.removeprefix("data:").strip()
                    if data == "[DONE]":
                        break
                    payload = json.loads(data)
                    delta = _extract_stream_delta(payload)
                    if delta:
                        message_parts.append(delta)
                        yield {"type": "token", "content": delta}
            message = "".join(message_parts).strip()
            if message:
                yield {"type": "done", "message": message, "debug": {"used": True, "endpoint": endpoint, "cost_ms": round((time.time() - started) * 1000, 2), "stream": True}}
                return
            last_error = "missing_stream_content"
        except HTTPError as exc:
            last_error = f"HTTP {exc.code}: {exc.read().decode('utf-8', errors='replace')[:300]}"
        except (URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
            last_error = f"{type(exc).__name__}: {exc}"
    logger.warning("Streaming final NLG LLM failed: %s", last_error)
    yield {"type": "token", "content": fallback}
    yield {"type": "done", "message": fallback, "debug": {"used": False, "reason": last_error or "unknown_error", "cost_ms": round((time.time() - started) * 1000, 2), "stream": True}}

def generate_final_response(query: str, tool_response: dict[str, Any], fallback: str, timeout: float = 60.0) -> tuple[str, dict[str, Any]]:
    """Generate the final user-facing response with the configured LLM.

    The rule engine still decides route and safety boundaries. This helper only
    performs final NLG so the user sees a natural answer based on tool output.
    """

    if os.getenv("SKYOPS_DISABLE_NLG_LLM", "false").lower() in {"1", "true", "yes", "on"}:
        return fallback, {"used": False, "reason": "disabled_by_env"}

    settings = load_settings()
    if not settings.llm.api_key or not settings.llm.base_url:
        return fallback, {"used": False, "reason": "llm_not_configured"}

    body = _build_nlg_body(query, tool_response, stream=False)
    result = chat_completion(
        messages=body["messages"],
        purpose="final_nlg",
        timeout=timeout,
        temperature=float(body.get("temperature", 0.2)),
    )
    if not result.used:
        logger.warning("Final NLG LLM failed: %s", result.error)
        return fallback, {"used": False, "reason": result.error or "unknown_error", "cost_ms": result.cost_ms}
    answer = message_content(result.payload)
    if not answer:
        logger.warning("Final NLG LLM failed: missing_content")
        return fallback, {"used": False, "reason": "missing_content", "cost_ms": result.cost_ms}
    return answer, {"used": True, "endpoint": result.endpoint, "cost_ms": result.cost_ms}

