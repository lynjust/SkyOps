import pytest

from app.agents.orchestrator import AgentOrchestrator
from app.conversation.memory_service import ConversationMemoryService
from app.conversation.store import InMemoryConversationMemoryStore
from app.domain.models import AgentChatRequest


def test_memory_service_records_hierarchical_turns() -> None:
    service = ConversationMemoryService(InMemoryConversationMemoryStore())
    conversation_id = service.resolve_conversation_id("operator_001", "conv_test")
    service.append_turn(conversation_id, "operator_001", "user", "帮我规划巡检任务")
    service.update_working_memory(conversation_id, "operator_001", active_route="mission_planning", filled_slots={"site": "A区"}, missing_slots=["altitude_m"])
    service.append_turn(conversation_id, "operator_001", "assistant", "请补充飞行高度。")

    memory = service.get_or_create(conversation_id, "operator_001")
    assert len(memory.short_term) == 2
    assert memory.working.active_route == "mission_planning"
    assert memory.working.filled_slots["site"] == "A区"
    assert memory.working.missing_slots == ["altitude_m"]


@pytest.mark.asyncio
async def test_orchestrator_persists_conversation_id_and_memory() -> None:
    orchestrator = AgentOrchestrator()
    response1 = await orchestrator.handle_chat(AgentChatRequest(user_id="operator_001", message="明天巡检A区光伏板，飞行高度80米", context={"site_id": "solar_site_A"}, conversation_id="conv_memory_test"))
    response2 = await orchestrator.handle_chat(AgentChatRequest(user_id="operator_001", message="生成这个任务的报告", context={}, conversation_id=response1.conversation_id))

    assert response1.conversation_id == "conv_memory_test"
    assert response2.conversation_id == "conv_memory_test"
    memory = response2.structured_result["memory"]
    assert len(memory["recent_turns"]) >= 4
    assert memory["working_memory"]["active_route"] in {"mission_planning", "report"}


def test_conversation_history_keeps_latest_five() -> None:
    from app.conversation import conversation_memory_service

    user_id = "history_limit_user"
    for idx in range(7):
        conversation_id = f"conv_history_limit_{idx}"
        conversation_memory_service.append_turn(conversation_id, user_id, "user", f"task {idx}")

    items = conversation_memory_service.list_conversations(user_id)
    assert len(items) == 5
    assert all("conversation_id" in item for item in items)
    assert "conv_history_limit_0" not in {item["conversation_id"] for item in items}
    assert "conv_history_limit_1" not in {item["conversation_id"] for item in items}
