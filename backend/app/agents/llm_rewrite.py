"""Optional LLM rewrite stage for the main agent."""

from __future__ import annotations

import json
import logging
import time
from typing import Any

from app.config import load_settings
from app.llm_client import chat_completion, parse_json_content
from app.prompts.skyops_prompts import REWRITE_SYSTEM_PROMPT

logger = logging.getLogger("skyops.llm_rewrite")


def rewrite_with_llm(message: str, memory: dict[str, Any]) -> tuple[str | None, dict[str, Any]]:
    settings = load_settings()
    if not settings.agentic.llm_rewrite_enabled or not settings.llm.api_key or not settings.llm.base_url:
        return None, {"used": False, "reason": "disabled_or_not_configured"}
    started = time.time()
    result = chat_completion(
        messages=[
            {"role": "system", "content": REWRITE_SYSTEM_PROMPT},
            {"role": "user", "content": json.dumps({"message": message, "memory": memory}, ensure_ascii=False, default=str)[:8000]},
        ],
        purpose="rewrite",
        timeout=30.0,
        temperature=0,
    )
    if not result.used:
        return None, {"used": False, "reason": result.error, "cost_ms": result.cost_ms}
    parsed, parse_error = parse_json_content(result.payload)
    if parse_error or not parsed:
        logger.warning("LLM rewrite parse failed: %s", parse_error)
        return None, {"used": False, "reason": parse_error or "empty_json", "cost_ms": round((time.time() - started) * 1000, 2)}
    rewritten = str(parsed.get("rewritten_message") or "").strip()
    if not rewritten:
        return None, {"used": False, "reason": "rewritten_message is empty", "cost_ms": round((time.time() - started) * 1000, 2)}
    return rewritten, {"used": True, "cost_ms": result.cost_ms, "missing_context": parsed.get("missing_context", []), "memory_updates": parsed.get("memory_updates", {})}
