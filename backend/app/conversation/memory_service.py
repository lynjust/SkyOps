# -*- coding: utf-8 -*-
"""
SkyOps conversation memory service.

English learning note:
- The service hides Redis/in-memory storage details from agents.
- It implements hierarchical memory operations: recent turns, working task state,
  and long-term summary updates.

中文说明：Orchestrator 只调用这个 service，不直接操作 Redis。
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any

from app.config import load_settings
from app.conversation.models import ConversationMemory, ConversationTurn, LongTermMemory, WorkingMemory
from app.conversation.store import ConversationMemoryStore, build_memory_store

SHORT_TERM_MAX_TURNS = 12
SUMMARY_AFTER_TURNS = 10
MAX_USER_CONVERSATIONS = 5


class ConversationMemoryService:
    """High-level API for creating and updating multi-turn conversation memory."""

    def __init__(self, store: ConversationMemoryStore | None = None) -> None:
        self.store = store or build_memory_store(load_settings().redis)

    def resolve_conversation_id(self, user_id: str, requested_id: str | None = None) -> str:
        """Use caller-provided conversation id or create a stable new one."""

        if requested_id:
            return requested_id
        return f"conv_{user_id}_{uuid.uuid4().hex[:12]}"

    def get_or_create(self, conversation_id: str, user_id: str) -> ConversationMemory:
        """Load an existing memory object or create a new one."""

        existing = self.store.get(conversation_id)
        if existing:
            return existing
        memory = ConversationMemory(conversation_id=conversation_id, user_id=user_id)
        self.store.save(memory)
        return memory

    def append_turn(self, conversation_id: str, user_id: str, role: str, content: str, metadata: dict[str, Any] | None = None) -> ConversationMemory:
        """Append one turn to short-term memory and update long-term summary if needed."""

        memory = self.get_or_create(conversation_id, user_id)
        memory.short_term.append(ConversationTurn(role=role, content=content, metadata=metadata or {}))  # type: ignore[arg-type]
        if len(memory.short_term) > SHORT_TERM_MAX_TURNS:
            overflow = memory.short_term[:-SHORT_TERM_MAX_TURNS]
            memory.short_term = memory.short_term[-SHORT_TERM_MAX_TURNS:]
            memory.long_term = self._summarize_overflow(memory.long_term, overflow)
        elif len(memory.short_term) >= SUMMARY_AFTER_TURNS:
            memory.long_term = self._summarize_recent(memory)
        memory.updated_at = datetime.now(timezone.utc)
        self.store.save(memory)
        self.prune_user_conversations(user_id)
        return memory

    def update_working_memory(
        self,
        conversation_id: str,
        user_id: str,
        *,
        active_route: str | None = None,
        active_intent: str | None = None,
        filled_slots: dict[str, Any] | None = None,
        missing_slots: list[str] | None = None,
        pending_action: dict[str, Any] | None = None,
    ) -> ConversationMemory:
        """Merge task-state information into working memory."""

        memory = self.get_or_create(conversation_id, user_id)
        working = memory.working
        if active_route is not None:
            working.active_route = active_route
        if active_intent is not None:
            working.active_intent = active_intent
        if filled_slots:
            working.filled_slots.update(filled_slots)
        if missing_slots is not None:
            working.missing_slots = missing_slots
        if pending_action is not None:
            working.pending_action = pending_action
        working.updated_at = datetime.now(timezone.utc)
        memory.working = working
        memory.updated_at = datetime.now(timezone.utc)
        self.store.save(memory)
        return memory

    def clear_working_memory(self, conversation_id: str, user_id: str) -> ConversationMemory:
        """Clear in-progress task state after a workflow completes or is cancelled."""

        memory = self.get_or_create(conversation_id, user_id)
        memory.working = WorkingMemory()
        self.store.save(memory)
        return memory

    def compact_context(self, conversation_id: str, user_id: str) -> dict[str, Any]:
        """Return compact context for prompt rewriting, routing, and slot filling."""

        return self.get_or_create(conversation_id, user_id).compact_context()

    def list_conversations(self, user_id: str, limit: int = MAX_USER_CONVERSATIONS) -> list[dict[str, Any]]:
        """Return recent conversation summaries for the dashboard history rail."""

        memories = self.store.list_for_user(user_id)
        return [self._conversation_summary(memory) for memory in memories[:limit]]

    def prune_user_conversations(self, user_id: str, limit: int = MAX_USER_CONVERSATIONS) -> None:
        """Keep only the newest conversations for one user."""

        memories = self.store.list_for_user(user_id)
        for memory in memories[limit:]:
            self.store.delete(memory.conversation_id)

    def _conversation_summary(self, memory: ConversationMemory) -> dict[str, Any]:
        """Build a compact history item without exposing full memory payload."""

        first_user_turn = next((turn for turn in memory.short_term if turn.role == "user"), None)
        last_turn = memory.short_term[-1] if memory.short_term else None
        title_source = first_user_turn.content if first_user_turn else memory.conversation_id
        return {
            "conversation_id": memory.conversation_id,
            "title": title_source[:40],
            "active_route": memory.working.active_route,
            "active_intent": memory.working.active_intent,
            "turn_count": len(memory.short_term),
            "last_message": last_turn.content[:80] if last_turn else "",
            "created_at": memory.created_at.isoformat(),
            "updated_at": memory.updated_at.isoformat(),
        }

    def _summarize_overflow(self, long_term: LongTermMemory, overflow: list[ConversationTurn]) -> LongTermMemory:
        """Create a deterministic summary from evicted short-term turns."""

        snippets = [f"{turn.role}:{turn.content[:80]}" for turn in overflow if turn.content]
        if snippets:
            existing = long_term.summary.strip()
            joined = " | ".join(snippets)
            long_term.summary = (existing + " | " + joined).strip(" | ")[-1500:]
            long_term.updated_at = datetime.now(timezone.utc)
        return long_term

    def _summarize_recent(self, memory: ConversationMemory) -> LongTermMemory:
        """Refresh lightweight facts without calling an LLM."""

        long_term = memory.long_term
        if memory.working.active_route:
            long_term.facts["last_route"] = memory.working.active_route
        if memory.working.filled_slots:
            long_term.facts["last_filled_slots"] = dict(memory.working.filled_slots)
        long_term.updated_at = datetime.now(timezone.utc)
        return long_term


conversation_memory_service = ConversationMemoryService()