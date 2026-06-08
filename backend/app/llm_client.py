"""Shared OpenAI-compatible chat completion client for SkyOps LLM stages."""

from __future__ import annotations

import json
import logging
import time
from dataclasses import dataclass, field
from typing import Any
from urllib import request as urllib_request
from urllib.error import HTTPError, URLError

from app.config import load_settings

logger = logging.getLogger("skyops.llm_client")


@dataclass(frozen=True)
class ChatCompletionResult:
    """Normalized response from an OpenAI-compatible chat completion request."""

    used: bool
    payload: dict[str, Any] | None = None
    error: str | None = None
    cost_ms: float = 0.0
    purpose: str = "llm"
    model: str | None = None
    endpoint: str | None = None
    attempts: int = 0
    usage: dict[str, Any] = field(default_factory=dict)

    def model_dump(self) -> dict[str, Any]:
        return {
            "used": self.used,
            "error": self.error,
            "cost_ms": self.cost_ms,
            "purpose": self.purpose,
            "model": self.model,
            "endpoint": self.endpoint,
            "attempts": self.attempts,
            "usage": self.usage,
        }


def auth_header_value(api_key: str) -> str:
    stripped = api_key.strip()
    return stripped if stripped.lower().startswith("bearer ") else f"Bearer {stripped}"


def chat_completions_endpoint(base_url: str) -> str:
    cleaned = base_url.rstrip("/")
    return cleaned if cleaned.endswith("/chat/completions") else f"{cleaned}/chat/completions"


def chat_completion(
    *,
    messages: list[dict[str, Any]],
    purpose: str,
    tools: list[dict[str, Any]] | None = None,
    response_format: dict[str, Any] | None = None,
    timeout: float = 30.0,
    temperature: float = 0.0,
    retries: int = 0,
    extra_body: dict[str, Any] | None = None,
    model_id: str | None = None,
    base_url: str | None = None,
    api_key: str | None = None,
) -> ChatCompletionResult:
    """Call an OpenAI-compatible chat completion endpoint with normalized errors."""

    settings = load_settings()
    selected_model = model_id or settings.llm.model_id
    selected_base_url = base_url or settings.llm.base_url
    selected_api_key = api_key or settings.llm.api_key
    if not selected_api_key or not selected_base_url:
        return ChatCompletionResult(
            used=False,
            error="llm_not_configured",
            purpose=purpose,
            model=selected_model,
            endpoint=selected_base_url,
        )

    body: dict[str, Any] = {
        "model": selected_model,
        "messages": messages,
        "temperature": temperature,
        "stream": False,
    }
    if tools is not None:
        body["tools"] = tools
    if response_format is not None:
        body["response_format"] = response_format
    if extra_body:
        body.update(extra_body)

    endpoint = chat_completions_endpoint(selected_base_url)
    headers = {"Authorization": auth_header_value(selected_api_key), "Content-Type": "application/json"}
    started = time.time()
    attempts = max(1, retries + 1)
    last_error: str | None = None
    for attempt in range(1, attempts + 1):
        try:
            request_body = json.dumps(body, ensure_ascii=False).encode("utf-8")
            req = urllib_request.Request(endpoint, data=request_body, headers=headers, method="POST")
            with urllib_request.urlopen(req, timeout=timeout) as response:
                payload = json.loads(response.read().decode("utf-8"))
            return ChatCompletionResult(
                used=True,
                payload=payload,
                cost_ms=round((time.time() - started) * 1000, 2),
                purpose=purpose,
                model=selected_model,
                endpoint=endpoint,
                attempts=attempt,
                usage=payload.get("usage", {}) if isinstance(payload, dict) else {},
            )
        except HTTPError as exc:  # pragma: no cover - external endpoint behavior varies.
            try:
                error_body = exc.read().decode("utf-8", errors="replace")[:500]
            except OSError:
                error_body = ""
            last_error = f"HTTP {exc.code}: {error_body}" if error_body else f"HTTP Error {exc.code}"
            logger.warning("LLM %s request failed on attempt %s/%s: %s", purpose, attempt, attempts, last_error)
        except (OSError, URLError, TimeoutError, json.JSONDecodeError) as exc:  # pragma: no cover - external endpoint behavior varies.
            last_error = str(exc)
            logger.warning("LLM %s request failed on attempt %s/%s: %s", purpose, attempt, attempts, last_error)

    return ChatCompletionResult(
        used=False,
        error=last_error or "llm_request_failed",
        cost_ms=round((time.time() - started) * 1000, 2),
        purpose=purpose,
        model=selected_model,
        endpoint=endpoint,
        attempts=attempts,
    )


def message_content(payload: dict[str, Any] | None) -> str:
    """Extract assistant content from a chat completion payload."""

    if not isinstance(payload, dict):
        return ""
    try:
        return str(payload["choices"][0]["message"].get("content") or "").strip()
    except (KeyError, TypeError, IndexError):
        return ""


def tool_calls(payload: dict[str, Any] | None) -> list[dict[str, Any]] | None:
    """Extract tool calls from a chat completion payload."""

    if not isinstance(payload, dict):
        return None
    try:
        calls = payload["choices"][0]["message"].get("tool_calls")
    except (KeyError, TypeError, IndexError):
        return None
    return calls if isinstance(calls, list) else None


def parse_json_content(payload: dict[str, Any] | None) -> tuple[dict[str, Any] | None, str | None]:
    """Parse assistant content as a JSON object."""

    content = message_content(payload)
    if not content:
        return None, "empty_content"
    try:
        parsed = json.loads(content)
    except json.JSONDecodeError as exc:
        return None, str(exc)
    if not isinstance(parsed, dict):
        return None, "content_not_json_object"
    return parsed, None
