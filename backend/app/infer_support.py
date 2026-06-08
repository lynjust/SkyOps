"""Compatibility facade for SkyOps executable intent tool selection.

New code should use ``app.intent.predict_intent`` and consume the structured
``IntentPrediction`` object. This module preserves legacy helpers used by the
standalone NLU API, ActionRouter integration tests, and benchmark scripts.
"""

from __future__ import annotations

from typing import Any

from app.intent.legacy_nlu_adapter import (
    display_name_for_function,
    format_nlu,
    ids_for_display_name,
    parse_legacy_nlu,
)
from app.intent.pipeline import predict_intent
from app.intent.recall import (
    local_intent_recall,
    local_intent_scores,
    local_recall_confidence,
    recall_intent_candidates,
    remote_intent_recall,
    should_use_llm_recall,
)
from app.intent.selector import choose_intent_with_tools, tools_for_candidates
from app.intent.slot_extractor import extract_slots_from_query


def merge_candidate_funcs(
    query: str,
    trace_id: str,
    intent_url: str = "",
    enable_remote_recall: bool = False,
    enable_llm_recall: bool | None = None,
) -> list[str]:
    """Compatibility wrapper returning merged candidate function names."""

    candidates, _debug = recall_intent_candidates(query, trace_id, intent_url, enable_remote_recall, enable_llm_recall)
    return candidates


def send_messages(messages: list[dict[str, str]], tool_lst: list[dict[str, Any]], timeout: float = 80.0) -> list[dict[str, Any]] | None:
    """Compatibility wrapper for direct function-call selection.

    Prefer ``choose_intent_with_tools`` in new code. This function keeps the old
    benchmark/debug contract and returns only raw tool calls.
    """

    query = messages[-1].get("content", "") if messages else ""
    candidates = [tool.get("function", {}).get("name", "") for tool in tool_lst]
    _function, _slots, tool_calls, _debug = choose_intent_with_tools(query, candidates, tool_lst, timeout=timeout)
    return tool_calls


def predict_nlu(
    query: str,
    trace_id: str,
    intent_url: str = "",
    enable_remote_recall: bool = False,
    allowed_function_tools: list[dict[str, Any]] | None = None,
    enable_llm_recall: bool | None = None,
) -> tuple[str, dict[str, Any]]:
    """Return legacy Chinese NLU string plus debug metadata."""

    prediction = predict_intent(
        query=query,
        trace_id=trace_id,
        intent_url=intent_url,
        enable_remote_recall=enable_remote_recall,
        allowed_function_tools=allowed_function_tools,
        enable_llm_recall=enable_llm_recall,
    )
    nlu = format_nlu(prediction.display_name, prediction.slots)
    debug = {
        "candidates": prediction.candidates,
        "tool_calls": prediction.tool_calls,
        "function": prediction.function,
        "llm_error": prediction.debug.get("llm_error"),
        "llm_recall_enabled": prediction.debug.get("llm_recall_enabled"),
        "llm_recall_candidates": prediction.debug.get("llm_recall_candidates", []),
        "llm_recall_error": prediction.debug.get("llm_recall_error"),
        "local_candidates": prediction.debug.get("local_candidates", []),
        "local_scores": prediction.debug.get("local_scores", []),
        "local_recall_confidence": prediction.debug.get("local_recall_confidence"),
        "remote_candidates": prediction.debug.get("remote_candidates", []),
        "status": prediction.status,
        "confidence": prediction.confidence,
        "clarification": prediction.clarification.model_dump() if prediction.clarification else None,
        "structured": prediction.model_dump(),
        "cost": prediction.debug.get("cost"),
    }
    return nlu, debug


def intent_to_ids(intent: str) -> tuple[str | None, str]:
    """Map a Chinese display intent back to legacy intent id and function name."""

    return ids_for_display_name(intent)


__all__ = [
    "display_name_for_function",
    "extract_slots_from_query",
    "format_nlu",
    "intent_to_ids",
    "local_intent_recall",
    "local_intent_scores",
    "local_recall_confidence",
    "merge_candidate_funcs",
    "parse_legacy_nlu",
    "predict_intent",
    "predict_nlu",
    "remote_intent_recall",
    "send_messages",
    "should_use_llm_recall",
    "tools_for_candidates",
]
