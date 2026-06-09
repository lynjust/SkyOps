"""Conversation memory package for SkyOps multi-turn dialogue.

English interview note:
- Importing ``conversation_memory_service`` gives the orchestrator and API a
  single shared memory service.
- The package exposes the service, while models and stores remain available for
  tests or future dependency injection.

中文说明：
- 这里导出一个共享的对话记忆服务，供主编排器和 API 使用。
- 模型和存储实现仍在子模块中，方便单测或未来替换依赖。
"""

from app.conversation.memory_service import conversation_memory_service

__all__ = ["conversation_memory_service"]
