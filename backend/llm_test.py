# -*- coding: utf-8 -*-
"""
SkyOps LLM connectivity test.

English learning note:
- This script reads the shared `config/config.ini` file through `app.config.load_settings()`.
- It sends one OpenAI-compatible chat-completions request to the configured model.
- It masks the API key in console output so logs can be shared safely.

中文说明：用于测试 config.ini 中配置的豆包/火山引擎/OpenAI-compatible LLM 接口是否能正常返回文本。
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from dataclasses import dataclass
from typing import Any
from urllib import request as urllib_request
from urllib.error import HTTPError, URLError

from app.config import load_settings


@dataclass(frozen=True)
class LLMTestResult:
    """One request attempt result for a candidate chat-completions endpoint."""

    ok: bool
    endpoint: str
    status_code: int | None
    answer: str | None
    error: str | None
    elapsed_sec: float
    raw: dict[str, Any] | None = None


def mask_secret(value: str) -> str:
    """Hide most of an API key while keeping enough characters for debugging."""

    if not value:
        return "<empty>"
    if len(value) <= 10:
        return "***"
    return f"{value[:4]}...{value[-4:]}"


def auth_header_value(api_key: str) -> str:
    """Return an Authorization header value accepted by OpenAI-compatible APIs.

    Volcengine Ark/Doubao usually expects `Authorization: Bearer <key>`. If the
    user already wrote `Bearer ...` in config.ini, preserve it as-is.
    """

    stripped = api_key.strip()
    if stripped.lower().startswith("bearer "):
        return stripped
    return f"Bearer {stripped}"


def candidate_endpoints(base_url: str) -> list[str]:
    """Build safe candidate endpoints from a configured base URL.

    SkyOps only tests the configured base URL. Do not auto-rewrite Volcengine
    Ark coding endpoints to `/api/v3`, because that can use a different billing
    path.
    """

    cleaned = base_url.rstrip("/")
    if cleaned.endswith("/chat/completions"):
        candidates = [cleaned]
    else:
        candidates = [f"{cleaned}/chat/completions"]

    # Preserve order while removing duplicates.
    unique: list[str] = []
    for item in candidates:
        if item not in unique:
            unique.append(item)
    return unique


def extract_answer(payload: dict[str, Any]) -> str | None:
    """Extract assistant text from an OpenAI-compatible response payload."""

    choices = payload.get("choices") or []
    if not choices:
        return None
    message = choices[0].get("message") or {}
    content = message.get("content")
    if isinstance(content, str):
        return content.strip()
    return None


def call_llm(endpoint: str, model_id: str, api_key: str, prompt: str, timeout: float) -> LLMTestResult:
    """Send one chat-completions request and return a structured result."""

    started = time.time()
    body = {
        "model": model_id,
        "messages": [
            {"role": "system", "content": "You are a concise connectivity test assistant."},
            {"role": "user", "content": prompt},
        ],
        "temperature": 0,
        "stream": False,
    }
    headers = {
        "Authorization": auth_header_value(api_key),
        "Content-Type": "application/json",
    }
    req = urllib_request.Request(
        endpoint,
        data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    try:
        with urllib_request.urlopen(req, timeout=timeout) as response:
            raw_text = response.read().decode("utf-8")
            payload = json.loads(raw_text)
        answer = extract_answer(payload)
        return LLMTestResult(
            ok=bool(answer),
            endpoint=endpoint,
            status_code=response.status,
            answer=answer,
            error=None if answer else "Response did not contain choices[0].message.content.",
            elapsed_sec=time.time() - started,
            raw=payload,
        )
    except HTTPError as exc:
        error_body = exc.read().decode("utf-8", errors="replace")[:1000]
        return LLMTestResult(False, endpoint, exc.code, None, f"HTTP {exc.code}: {error_body}", time.time() - started)
    except (URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
        return LLMTestResult(False, endpoint, None, None, f"{type(exc).__name__}: {exc}", time.time() - started)


def main() -> int:
    """CLI entry point for the LLM test."""

    parser = argparse.ArgumentParser(description="Test SkyOps LLM connectivity from config/config.ini")
    parser.add_argument("--prompt", default="请用一句话回复：SkyOps LLM test OK", help="Prompt sent to the configured LLM.")
    parser.add_argument("--timeout", type=float, default=20.0, help="Request timeout in seconds.")
    parser.add_argument("--raw", action="store_true", help="Print the raw JSON response when the request succeeds.")
    args = parser.parse_args()

    settings = load_settings()
    if not settings.llm.api_key:
        print("[FAIL] config.ini [llm].api_key is empty.")
        return 2
    if not settings.llm.base_url:
        print("[FAIL] config.ini [llm].base_url is empty.")
        return 2

    endpoints = candidate_endpoints(settings.llm.base_url)
    print("SkyOps LLM test")
    print(f"provider: {settings.llm.provider}")
    print(f"model_id: {settings.llm.model_id}")
    print(f"api_key:  {mask_secret(settings.llm.api_key)}")
    print(f"prompt:   {args.prompt}")
    print("")

    failures: list[LLMTestResult] = []
    for endpoint in endpoints:
        print(f"Trying endpoint: {endpoint}")
        result = call_llm(endpoint, settings.llm.model_id, settings.llm.api_key, args.prompt, args.timeout)
        if result.ok:
            print(f"[OK] status={result.status_code}, elapsed={result.elapsed_sec:.2f}s")
            print(f"answer: {result.answer}")
            if endpoint != endpoints[0]:
                print("")
                print("Note: fallback endpoint succeeded. Consider updating config.ini [llm].base_url to:")
                print(endpoint.removesuffix("/chat/completions"))
            if args.raw and result.raw is not None:
                print(json.dumps(result.raw, ensure_ascii=False, indent=2))
            return 0
        failures.append(result)
        print(f"[FAIL] elapsed={result.elapsed_sec:.2f}s error={result.error}")
        print("")

    print("All candidate endpoints failed.")
    for item in failures:
        print(f"- {item.endpoint}: {item.error}")
    return 1


if __name__ == "__main__":
    sys.exit(main())