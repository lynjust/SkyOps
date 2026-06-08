# -*- coding: utf-8 -*-
"""
SkyOps conversation memory models.

English learning note:
- Short-term memory stores recent dialogue turns.
- Working memory stores task state and missing slots for multi-turn completion.
- Long-term memory stores a compact summary for future context.

中文说明：分级记忆 = 短期对话 + 工作记忆 + 长期摘要。
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Literal

from pydantic import BaseModel, Field

MemoryRole = Literal["user", "assistant", "system", "tool"]


class ConversationTurn(BaseModel):
    """One message-level memory record."""

    role: MemoryRole
    content: str
    metadata: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class WorkingMemory(BaseModel):
    """Current in-progress task state for slot filling and workflow continuation."""

    active_route: str | None = None
    active_intent: str | None = None
    filled_slots: dict[str, Any] = Field(default_factory=dict)
    missing_slots: list[str] = Field(default_factory=list)
    pending_action: dict[str, Any] | None = None
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class LongTermMemory(BaseModel):
    """Compact conversation-level summary retained longer than recent turns."""

    summary: str = ""
    facts: dict[str, Any] = Field(default_factory=dict)
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class ConversationMemory(BaseModel):
    """All memory tiers for one conversation."""

    conversation_id: str
    user_id: str
    short_term: list[ConversationTurn] = Field(default_factory=list)
    working: WorkingMemory = Field(default_factory=WorkingMemory)
    long_term: LongTermMemory = Field(default_factory=LongTermMemory)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    def compact_context(self, max_turns: int = 6) -> dict[str, Any]:
        """Return a small context object suitable for AgentRouter and LLM prompts."""

        return {
            "conversation_id": self.conversation_id,
            "user_id": self.user_id,
            "recent_turns": [turn.model_dump(mode="json") for turn in self.short_term[-max_turns:]],
            "working_memory": self.working.model_dump(mode="json"),
            "long_term_summary": self.long_term.model_dump(mode="json"),
        }