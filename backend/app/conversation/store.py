# -*- coding: utf-8 -*-
"""
SkyOps conversation memory stores.

English learning note:
- RedisConversationMemoryStore is used when Redis is configured and reachable.
- InMemoryConversationMemoryStore is a safe fallback for local development and tests.
- Both stores implement the same small interface.

中文说明：优先 Redis，失败自动回退内存，避免 Redis 未启动导致后端不可用。
"""

from __future__ import annotations

import json
import logging
import threading
from datetime import datetime, timezone
from typing import Protocol

from app.config import RedisSettings
from app.conversation.models import ConversationMemory

logger = logging.getLogger("skyops.conversation")


class ConversationMemoryStore(Protocol):
    """Storage protocol implemented by Redis and in-memory stores."""

    def get(self, conversation_id: str) -> ConversationMemory | None: ...
    def save(self, memory: ConversationMemory) -> None: ...
    def delete(self, conversation_id: str) -> None: ...
    def list_for_user(self, user_id: str) -> list[ConversationMemory]: ...


class InMemoryConversationMemoryStore:
    """Thread-safe process-local fallback memory store."""

    def __init__(self) -> None:
        self._items: dict[str, ConversationMemory] = {}
        self._lock = threading.Lock()

    def get(self, conversation_id: str) -> ConversationMemory | None:
        with self._lock:
            item = self._items.get(conversation_id)
            return item.model_copy(deep=True) if item else None

    def save(self, memory: ConversationMemory) -> None:
        with self._lock:
            memory.updated_at = datetime.now(timezone.utc)
            self._items[memory.conversation_id] = memory.model_copy(deep=True)

    def delete(self, conversation_id: str) -> None:
        with self._lock:
            self._items.pop(conversation_id, None)

    def list_for_user(self, user_id: str) -> list[ConversationMemory]:
        with self._lock:
            items = [item.model_copy(deep=True) for item in self._items.values() if item.user_id == user_id]
        return sorted(items, key=lambda item: item.updated_at, reverse=True)


class RedisConversationMemoryStore:
    """Redis-backed memory store using JSON payloads per conversation."""

    def __init__(self, settings: RedisSettings) -> None:
        try:
            import redis
        except ImportError as exc:  # pragma: no cover - depends on optional package.
            raise RuntimeError("Optional dependency `redis` is not installed.") from exc
        self.settings = settings
        self.client = redis.Redis.from_url(settings.url, decode_responses=True)
        self.client.ping()

    def _key(self, conversation_id: str) -> str:
        return f"{self.settings.key_prefix}:conversation:{conversation_id}"

    def get(self, conversation_id: str) -> ConversationMemory | None:
        raw = self.client.get(self._key(conversation_id))
        if not raw:
            return None
        return ConversationMemory.model_validate(json.loads(raw))

    def save(self, memory: ConversationMemory) -> None:
        memory.updated_at = datetime.now(timezone.utc)
        self.client.set(self._key(memory.conversation_id), memory.model_dump_json(), ex=self.settings.long_term_ttl_sec)

    def delete(self, conversation_id: str) -> None:
        self.client.delete(self._key(conversation_id))

    def list_for_user(self, user_id: str) -> list[ConversationMemory]:
        pattern = f"{self.settings.key_prefix}:conversation:*"
        items: list[ConversationMemory] = []
        for key in self.client.scan_iter(match=pattern):
            raw = self.client.get(key)
            if not raw:
                continue
            try:
                memory = ConversationMemory.model_validate(json.loads(raw))
            except Exception:
                logger.warning("Skipping invalid conversation memory payload for key %s", key)
                continue
            if memory.user_id == user_id:
                items.append(memory)
        return sorted(items, key=lambda item: item.updated_at, reverse=True)


def build_memory_store(settings: RedisSettings) -> ConversationMemoryStore:
    """Build Redis store when enabled, otherwise return in-memory fallback."""

    if not settings.enabled:
        return InMemoryConversationMemoryStore()
    try:
        return RedisConversationMemoryStore(settings)
    except Exception as exc:  # pragma: no cover - Redis availability is environment-dependent.
        logger.warning("Redis memory store unavailable, falling back to in-memory store: %s", exc)
        return InMemoryConversationMemoryStore()