# -*- coding: utf-8 -*-
"""
SkyOps conversation memory service.

English interview note:
- The service hides Redis/in-memory storage details from agents.
- It implements hierarchical memory operations: recent turns, working task state,
  and long-term summary updates.
- The orchestrator uses this service to provide continuity between turns, for
  example resolving "this mission" into the previous mission id.
- Memory is context, not permission. It should never authorize safety-critical
  execution by itself.

中文说明：Orchestrator 只调用这个 service，不直接操作 Redis。
"""

from __future__ import annotations

import uuid
from typing import Any

from app.config import load_settings
from app.conversation.models import ConversationMemory, ConversationTurn, LongTermMemory, WorkingMemory, utc_now
from app.conversation.store import ConversationMemoryStore, build_memory_store

SHORT_TERM_MAX_TURNS = 12
SUMMARY_AFTER_TURNS = 10
MAX_USER_CONVERSATIONS = 5
LONG_TERM_MEMORY_TRIGGERS = [
    "之前",
    "上次",
    "历史",
    "记得",
    "继续",
    "刚才",
    "这个任务",
    "该任务",
    "刚才那个任务",
    "这个报告",
    "该报告",
    "基于前面",
    "基于之前",
]


class ConversationMemoryService:
    """High-level API for creating and updating multi-turn conversation memory.

    English: This is the only object the orchestrator needs for memory. It
    keeps storage, pruning, and deterministic summarization behind one API.
    中文：编排器只需要调用这个服务；存储、裁剪、摘要都封装在这里。
    """

    def __init__(self, store: ConversationMemoryStore | None = None) -> None:
        self.store = store or build_memory_store(load_settings().redis)

    def resolve_conversation_id(self, user_id: str, requested_id: str | None = None) -> str:
        """Use caller-provided conversation id or create a new session id."""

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
        """Append one turn and update summaries/pruning when thresholds are hit."""

        memory = self.get_or_create(conversation_id, user_id)
        memory.short_term.append(ConversationTurn(role=role, content=content, metadata=metadata or {}))  # type: ignore[arg-type]
        if len(memory.short_term) > SHORT_TERM_MAX_TURNS:
            overflow = memory.short_term[:-SHORT_TERM_MAX_TURNS]
            memory.short_term = memory.short_term[-SHORT_TERM_MAX_TURNS:]
            memory.long_term = self._summarize_overflow(memory.long_term, overflow)
        elif len(memory.short_term) >= SUMMARY_AFTER_TURNS:
            memory.long_term = self._summarize_recent(memory)
        memory.updated_at = utc_now()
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
        """Merge task-state information into working memory.

        English: Filled slots are merged so a later turn can reuse known values;
        missing slots and pending actions are replaced because they represent
        the current task state.
        中文：filled_slots 采用合并，方便后续轮次复用；missing_slots 和 pending_action 表示当前状态，直接替换。
        """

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
        working.updated_at = utc_now()
        memory.working = working
        memory.updated_at = utc_now()
        self.store.save(memory)
        return memory

    def clear_working_memory(self, conversation_id: str, user_id: str) -> ConversationMemory:
        """Clear in-progress task state after a workflow completes or is cancelled."""

        memory = self.get_or_create(conversation_id, user_id)
        memory.working = WorkingMemory()
        self.store.save(memory)
        return memory

    def compact_context(
        self,
        conversation_id: str,
        user_id: str,
        *,
        message: str = "",
        include_long_term: bool | None = None,
    ) -> dict[str, Any]:
        """Return compact context for prompt rewriting, routing, and slot filling."""

        memory = self.get_or_create(conversation_id, user_id)
        load_long_term = self.should_load_long_term(message, memory) if include_long_term is None else include_long_term
        return memory.compact_context(include_long_term=load_long_term)

    def should_load_long_term(self, message: str, memory: ConversationMemory) -> bool:
        """Hook that decides whether long-term memory should enter this turn.

        English: Keep long-term memory out of the default prompt path, then load
        it only when the user asks for historical continuity or when useful facts
        exist and the wording references prior context.
        中文：长期记忆默认不进 prompt；只有用户表达“之前/继续/这个任务”等历史上下文需求时才注入。
        """

        if not (memory.long_term.summary or memory.long_term.facts):
            return False
        return any(trigger in message for trigger in LONG_TERM_MEMORY_TRIGGERS)

    def list_conversations(self, user_id: str, limit: int = MAX_USER_CONVERSATIONS) -> list[dict[str, Any]]:
        """Return recent conversation summaries for the dashboard history rail."""

        memories = self.store.list_for_user(user_id)
        return [self._conversation_summary(memory) for memory in memories[:limit]]

    def prune_user_conversations(self, user_id: str, limit: int = MAX_USER_CONVERSATIONS) -> None:
        """Keep only the newest conversations for one user.

        English: This MVP intentionally keeps a small history list to avoid
        unbounded local memory growth.
        中文：MVP 只保留少量历史，避免本地内存无限增长。
        """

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
        """Create a deterministic summary from evicted short-term turns.

        English: No LLM is used here; summaries are simple snippets so tests are
        stable and memory writes are explainable.
        中文：这里不使用 LLM，摘要由片段拼接生成，保证测试稳定、行为可解释。
        """

        snippets = [f"{turn.role}:{turn.content[:80]}" for turn in overflow if turn.content]
        if snippets:
            existing = long_term.summary.strip()
            joined = " | ".join(snippets)
            long_term.summary = (existing + " | " + joined).strip(" | ")[-1500:]
            long_term.updated_at = utc_now()
        return long_term

    def _summarize_recent(self, memory: ConversationMemory) -> LongTermMemory:
        """Refresh lightweight facts without calling an LLM."""

        long_term = memory.long_term
        if memory.working.active_route:
            long_term.facts["last_route"] = memory.working.active_route
        if memory.working.filled_slots:
            long_term.facts["last_filled_slots"] = dict(memory.working.filled_slots)
        long_term.updated_at = utc_now()
        return long_term


conversation_memory_service = ConversationMemoryService()
