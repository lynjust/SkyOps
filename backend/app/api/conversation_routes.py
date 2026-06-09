""" 
SkyOps detailed comment: Conversation memory inspection endpoints.

English interview note:
- These endpoints are intentionally small and operator/debug oriented.
- They expose hierarchical memory so the dashboard can show what the agent remembers.
- Memory is supportive context only. It should not be treated as authorization
  to execute a drone action.

中文说明：用于 Dashboard 或调试查看/清空多轮对话分级记忆。
"""

from fastapi import APIRouter, HTTPException

from app.conversation import conversation_memory_service

router = APIRouter(prefix="/api/conversations", tags=["conversations"])


@router.get("")
def list_conversations(user_id: str = "operator_001") -> dict[str, list[dict]]:
    """Return the latest cached conversations for one dashboard user."""

    return {"items": conversation_memory_service.list_conversations(user_id)}


@router.get("/{conversation_id}/memory")
def get_memory(conversation_id: str, user_id: str = "operator_001") -> dict:
    """Return hierarchical memory for one conversation.

    English: The service currently creates missing memory records on demand, so
    the 404 branch is mostly a defensive guard.
    中文：当前服务会按需创建记忆记录，404 分支主要是防御性保护。
    """

    memory = conversation_memory_service.get_or_create(conversation_id, user_id)
    if not memory:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return memory.model_dump(mode="json")


@router.delete("/{conversation_id}/memory")
def clear_memory(conversation_id: str) -> dict[str, str]:
    """Delete one conversation memory record."""

    conversation_memory_service.store.delete(conversation_id)
    return {"status": "deleted", "conversation_id": conversation_id}
