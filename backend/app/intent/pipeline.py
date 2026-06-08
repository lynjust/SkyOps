"""Structured intent tool selection pipeline."""

from __future__ import annotations

import time
from typing import Any

from app.intent.legacy_nlu_adapter import display_name_for_function, intent_id_for_function
from app.intent.recall import recall_intent_candidates
from app.intent.schema import IntentPrediction
from app.intent.selector import choose_intent_with_tools, detect_clarification


def _prediction_confidence(local_confidence: str, selected_by_llm: bool, function_name: str) -> str:
    if function_name == "Unknown":
        return "none"
    if selected_by_llm:
        return "high" if local_confidence in {"high", "low"} else "medium"
    return local_confidence if local_confidence in {"high", "low"} else "low"


def predict_intent(
    query: str,
    trace_id: str,
    intent_url: str = "",
    enable_remote_recall: bool = False,
    allowed_function_tools: list[dict[str, Any]] | None = None,
    enable_llm_recall: bool | None = None,
) -> IntentPrediction:
    """Return structured executable intent selection without executing tools."""

    started = time.time()
    candidates, recall_debug = recall_intent_candidates(
        query=query,
        trace_id=trace_id,
        intent_url=intent_url,
        enable_remote_recall=enable_remote_recall,
        enable_llm_recall=enable_llm_recall,
    )
    recall_candidates = []
    for item in recall_debug.get("local_scores", []):
        if isinstance(item, dict):
            from app.intent.schema import RecallCandidate

            recall_candidates.append(
                RecallCandidate(
                    function=str(item.get("function", "")),
                    score=float(item.get("score", 0)),
                    source=str(item.get("source", "local_keywords")),
                    matched_keywords=[str(value) for value in item.get("matched_keywords", []) if value],
                )
            )

    clarification = detect_clarification(query, candidates)
    if clarification:
        return IntentPrediction(
            status="clarification_required",
            function="Unknown",
            intent_id="9999",
            display_name="未知",
            slots={},
            confidence="low",
            candidates=candidates,
            recall_candidates=recall_candidates,
            clarification=clarification,
            debug={**recall_debug, "cost": time.time() - started},
        )

    if candidates == ["Unknown"]:
        return IntentPrediction(
            status="unknown",
            function="Unknown",
            intent_id="9999",
            display_name="未知",
            slots={},
            confidence="none",
            candidates=candidates,
            recall_candidates=recall_candidates,
            debug={**recall_debug, "cost": time.time() - started},
        )

    function_name, slots, tool_calls, selection_debug = choose_intent_with_tools(query, candidates, allowed_function_tools)
    intent_id = intent_id_for_function(function_name) or "9999"
    display_name = display_name_for_function(function_name)
    status = "unknown" if function_name == "Unknown" else "selected"
    return IntentPrediction(
        status=status,
        function=function_name,
        intent_id=intent_id,
        display_name=display_name,
        slots=slots,
        confidence=_prediction_confidence(recall_debug.get("local_recall_confidence", "none"), bool(selection_debug.get("selection_used_llm")), function_name),
        candidates=candidates,
        recall_candidates=recall_candidates,
        tool_calls=tool_calls,
        debug={**recall_debug, **selection_debug, "cost": time.time() - started},
    )
