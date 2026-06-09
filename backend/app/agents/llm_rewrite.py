"""Optional LLM rewrite stage for the main agent.

English interview note:
- The rewrite stage resolves light conversational references before routing,
  for example "this mission" -> the mission id stored in memory.
- It is optional and feature-flagged by ``[agentic].llm_rewrite_enabled``.
- If the LLM is disabled, missing, or returns invalid JSON, the orchestrator
  falls back to deterministic reference replacement.

中文说明：
- rewrite 阶段用于路由前改写上下文引用，例如“这个任务”替换成记忆里的任务 ID。
- 该能力是可选 LLM 增强，由配置开关控制。
- LLM 不可用时不会影响主流程，会回退到确定性规则。
"""

from __future__ import annotations

import json
import logging
import time
from typing import Any

from app.config import load_settings
from app.llm_client import chat_completion, parse_json_content
from app.prompts.skyops_prompts import REWRITE_SYSTEM_PROMPT

logger = logging.getLogger("skyops.llm_rewrite")


def _rewrite_memory_view(memory: dict[str, Any]) -> dict[str, Any]:
    """Return the smallest memory view needed by the rewrite prompt."""

    working = memory.get("working_memory") if isinstance(memory.get("working_memory"), dict) else {}
    long_term = memory.get("long_term_summary") if isinstance(memory.get("long_term_summary"), dict) else {}
    recent_turns = memory.get("recent_turns") if isinstance(memory.get("recent_turns"), list) else []
    return {
        "recent_turns": recent_turns[-4:],
        "working_memory": {
            key: working.get(key)
            for key in ["active_route", "active_intent", "filled_slots", "missing_slots", "pending_action"]
            if working.get(key) not in (None, {}, [])
        },
        "long_term_summary": long_term,
    }


def rewrite_with_llm(message: str, memory: dict[str, Any]) -> tuple[str | None, dict[str, Any]]:
    """Return a rewritten message plus debug metadata, or ``None`` on fallback.

    English: The LLM must return JSON so the caller can safely inspect fields.
    中文：要求 LLM 返回 JSON，方便调用方结构化解析，避免把自然语言当控制指令。
    """

    settings = load_settings()
    if not settings.agentic.llm_rewrite_enabled or not settings.llm.api_key or not settings.llm.base_url:
        return None, {"used": False, "reason": "disabled_or_not_configured"}
    started = time.time()
    result = chat_completion(
        messages=[
            {"role": "system", "content": REWRITE_SYSTEM_PROMPT},
            {"role": "user", "content": json.dumps({"message": message, "memory": _rewrite_memory_view(memory)}, ensure_ascii=False, default=str)[:5000]},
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
