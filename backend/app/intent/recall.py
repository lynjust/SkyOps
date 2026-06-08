"""Intent tool recall using deterministic rules plus optional small-model fallback."""

from __future__ import annotations

import json
import logging
import os
import time
import uuid
from typing import Any
from urllib import request as urllib_request
from urllib.error import URLError

from app.config import load_settings
from app.intent.schema import RecallCandidate
from app.llm_client import chat_completion, parse_json_content
from app.llm_tools.tool_registry import intent_recall_catalog, intent_to_function_map, local_intent_rules
from app.prompts.skyops_prompts import INTENT_TOOL_RECALL_SYSTEM_PROMPT

logger = logging.getLogger("skyops.intent_recall")

LOCAL_INTENT_RULES = local_intent_rules()
INTENT_TO_FUNC = intent_to_function_map()
HELP_QUERY_PATTERNS = ["怎么设置", "如何设置", "怎么用", "怎么打开", "教程", "说明", "为什么", "是什么意思", "什么意思", "有什么区别"]


def local_intent_scores(query: str, topk: int = 6) -> list[RecallCandidate]:
    """Return deterministic keyword recall scores with matched-keyword evidence."""

    if any(pattern in query for pattern in HELP_QUERY_PATTERNS):
        return []

    matched: list[RecallCandidate] = []
    for func_name, keywords in LOCAL_INTENT_RULES.items():
        matched_keywords = [keyword for keyword in keywords if keyword and keyword in query]
        if matched_keywords:
            matched.append(
                RecallCandidate(
                    function=func_name,
                    score=float(len(matched_keywords)),
                    source="local_keywords",
                    matched_keywords=matched_keywords,
                )
            )
    matched.sort(key=lambda item: item.score, reverse=True)
    return matched[:topk]


def local_recall_confidence(scored: list[RecallCandidate]) -> str:
    """Classify whether local keyword recall is strong enough to skip LLM recall."""

    if not scored:
        return "none"
    if len(scored) == 1:
        return "high" if scored[0].score >= 1 else "low"
    top_score = scored[0].score
    second_score = scored[1].score
    if top_score >= 2 and top_score > second_score:
        return "high"
    return "low"


def should_use_llm_recall(scored: list[RecallCandidate]) -> bool:
    """Use LLM recall only when deterministic recall is weak or ambiguous."""

    return local_recall_confidence(scored) in {"none", "low"}


def local_intent_recall(query: str, topk: int = 6) -> list[str]:
    """Compatibility helper returning local candidate function names."""

    funcs = [item.function for item in local_intent_scores(query, topk)]
    if not funcs:
        return ["Unknown"]
    if "Unknown" not in funcs:
        funcs.append("Unknown")
    return funcs


def remote_intent_recall(query: str, trace_id: str, intent_url: str, enabled: bool, timeout: float = 1.5) -> list[str]:
    """Optionally call a legacy remote recall service and map returned ids to function names."""

    if not enabled or not intent_url:
        return []
    try:
        body = json.dumps({"query": query, "trace_id": trace_id or str(uuid.uuid1())}, ensure_ascii=False).encode("utf-8")
        req = urllib_request.Request(intent_url, data=body, headers={"Content-Type": "application/json"}, method="POST")
        with urllib_request.urlopen(req, timeout=timeout) as response:
            intent_rec = json.loads(response.read().decode("utf-8"))
        ids = str(intent_rec.get("data", "")).split(",")
        return [func for intent_id in ids if (func := INTENT_TO_FUNC.get(intent_id))]
    except (OSError, URLError, json.JSONDecodeError) as exc:  # pragma: no cover - legacy network path.
        logger.warning("Remote intent recall failed: %s", exc)
        return []


def llm_intent_recall(query: str, topk: int | None = None, timeout: float | None = None) -> tuple[list[str], dict[str, Any]]:
    """Recall candidate intent function names with a small OpenAI-compatible model."""

    settings = load_settings()
    if not settings.intent_recall_llm.enabled or os.getenv("SKYOPS_DISABLE_NLU_LLM", "false").lower() in {"1", "true", "yes", "on"}:
        return [], {"used": False, "reason": "disabled_by_env"}

    effective_topk = topk or settings.intent_recall_llm.max_candidates
    effective_timeout = timeout or settings.intent_recall_llm.timeout_sec
    catalog = intent_recall_catalog()
    compact_catalog = [
        {
            "function_name": item["function_name"],
            "display_name": item["display_name"],
            "description": item["description"],
            "slots": item["slots"],
            "keywords": item["keywords"][:12],
        }
        for item in catalog
    ]
    started = time.time()
    result = chat_completion(
        messages=[
            {"role": "system", "content": INTENT_TOOL_RECALL_SYSTEM_PROMPT},
            {
                "role": "user",
                "content": json.dumps({"query": query, "topk": effective_topk, "candidate_catalog": compact_catalog}, ensure_ascii=False),
            },
        ],
        purpose="intent_recall",
        timeout=effective_timeout,
        temperature=0,
        model_id=settings.intent_recall_llm.model_id,
        base_url=settings.intent_recall_llm.base_url,
        api_key=settings.intent_recall_llm.api_key,
    )
    if not result.used:
        return [], {"used": False, "reason": result.error, "cost_ms": result.cost_ms}
    parsed, parse_error = parse_json_content(result.payload)
    if parse_error or not parsed:
        return [], {"used": False, "reason": parse_error or "empty_json", "cost_ms": round((time.time() - started) * 1000, 2)}

    valid_names = {item["function_name"] for item in catalog}
    candidates: list[str] = []
    for candidate in parsed.get("candidates", []):
        name = str(candidate)
        if name in valid_names and name not in candidates:
            candidates.append(name)
        if len(candidates) >= effective_topk:
            break
    return candidates, {**result.model_dump(), "candidates": candidates}


def recall_intent_candidates(
    query: str,
    trace_id: str,
    intent_url: str = "",
    enable_remote_recall: bool = False,
    enable_llm_recall: bool | None = None,
    max_candidates: int = 8,
) -> tuple[list[str], dict[str, Any]]:
    """Merge local, optional LLM, and optional remote recall candidates."""

    local_scored = local_intent_scores(query)
    local_candidates = [item.function for item in local_scored] or ["Unknown"]
    if "Unknown" not in local_candidates:
        local_candidates.append("Unknown")
    settings = load_settings()
    llm_recall_requested = settings.intent_recall_llm.enabled if enable_llm_recall is None else enable_llm_recall
    confidence = local_recall_confidence(local_scored)
    use_llm_recall = llm_recall_requested and should_use_llm_recall(local_scored)
    llm_candidates, llm_debug = llm_intent_recall(query) if use_llm_recall else ([], {"used": False, "reason": "not_needed"})
    remote_candidates = remote_intent_recall(query, trace_id, intent_url, enable_remote_recall)

    merged: list[str] = []
    for func in local_candidates + llm_candidates + remote_candidates + ["Unknown"]:
        if func not in merged:
            merged.append(func)

    debug = {
        "local_candidates": local_candidates,
        "local_scores": [item.model_dump() for item in local_scored],
        "local_recall_confidence": confidence,
        "llm_recall_requested": llm_recall_requested,
        "llm_recall_enabled": use_llm_recall,
        "llm_recall_candidates": llm_candidates,
        "llm_recall_error": llm_debug.get("reason") if not llm_debug.get("used") else None,
        "llm_recall_debug": llm_debug,
        "remote_candidates": remote_candidates,
    }
    return merged[:max_candidates], debug
