"""Structured intent prediction models."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

IntentStatus = Literal["selected", "unknown", "clarification_required"]


@dataclass(frozen=True)
class RecallCandidate:
    """One recalled intent function candidate with explainable evidence."""

    function: str
    score: float
    source: str
    matched_keywords: list[str] = field(default_factory=list)

    def model_dump(self) -> dict[str, Any]:
        return {
            "function": self.function,
            "score": self.score,
            "source": self.source,
            "matched_keywords": self.matched_keywords,
        }


@dataclass(frozen=True)
class ClarificationRequest:
    """A user-facing clarification prompt for ambiguous executable intent."""

    question: str
    options: list[str] = field(default_factory=list)
    reason: str = ""

    def model_dump(self) -> dict[str, Any]:
        return {"question": self.question, "options": self.options, "reason": self.reason}


@dataclass(frozen=True)
class IntentPrediction:
    """Structured result from recall + function selection + slot extraction."""

    status: IntentStatus
    function: str
    intent_id: str | None
    display_name: str
    slots: dict[str, str]
    confidence: str
    candidates: list[str]
    recall_candidates: list[RecallCandidate]
    tool_calls: list[dict[str, Any]] | None = None
    clarification: ClarificationRequest | None = None
    debug: dict[str, Any] = field(default_factory=dict)

    def model_dump(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "function": self.function,
            "intent_id": self.intent_id,
            "display_name": self.display_name,
            "slots": self.slots,
            "confidence": self.confidence,
            "candidates": self.candidates,
            "recall_candidates": [candidate.model_dump() for candidate in self.recall_candidates],
            "tool_calls": self.tool_calls,
            "clarification": self.clarification.model_dump() if self.clarification else None,
            "debug": self.debug,
        }
