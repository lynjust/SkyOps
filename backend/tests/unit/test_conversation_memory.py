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


def test_compact_context_keeps_only_prompt_relevant_memory() -> None:
    service = ConversationMemoryService(InMemoryConversationMemoryStore())
    conversation_id = service.resolve_conversation_id("operator_001", "conv_compact")
    service.append_turn(conversation_id, "operator_001", "user", "x" * 700, {"debug": "not_for_prompt"})
    service.update_working_memory(conversation_id, "operator_001", active_route="mission_planning", filled_slots={"task_id": "task_001"})

    context = service.compact_context(conversation_id, "operator_001")

    assert context["recent_turns"][0] == {"role": "user", "content": "x" * 500}
    assert context["working_memory"]["filled_slots"]["task_id"] == "task_001"
    assert "updated_at" not in context["working_memory"]
    assert context["memory_policy"]["content_limit_chars"] == 500
    assert context["memory_policy"]["long_term_loaded"] is False
    assert "long_term_summary" not in context


def test_long_term_memory_loads_only_when_hook_matches() -> None:
    service = ConversationMemoryService(InMemoryConversationMemoryStore())
    conversation_id = service.resolve_conversation_id("operator_001", "conv_long_term")
    memory = service.get_or_create(conversation_id, "operator_001")
    memory.long_term.summary = "上次规划了 task_001"
    service.store.save(memory)

    default_context = service.compact_context(conversation_id, "operator_001", message="查询电量")
    historical_context = service.compact_context(conversation_id, "operator_001", message="继续之前的任务")

    assert "long_term_summary" not in default_context
    assert historical_context["memory_policy"]["long_term_loaded"] is True
    assert historical_context["long_term_summary"]["summary"] == "上次规划了 task_001"


def test_orchestrator_deterministic_rewrite_uses_working_memory_slots() -> None:
    orchestrator = AgentOrchestrator()
    rewritten, debug = orchestrator._rewrite_user_input(
        "生成这个任务的报告",
        {"working_memory": {"filled_slots": {"task_id": "task_001"}}},
    )

    assert rewritten == "生成task_001的报告"
    assert debug["reason"] == "deterministic_fallback"


def test_agent_node_context_keeps_only_rewritten_message_and_runtime_state() -> None:
    orchestrator = AgentOrchestrator()
    node = type("Node", (), {"input_artifacts": ["mission_plan"]})()
    context = {
        "original_message": "生成这个任务的报告",
        "message": "生成task_001的报告",
        "rewritten_message": "生成task_001的报告",
        "rewrite_debug": {"used": False},
        "memory": {"working_memory": {"filled_slots": {"task_id": "task_001"}}},
    }
    card = type("Card", (), {"tool_manifest": {"tools": []}, "model_dump": lambda self: {"name": "report"}})()

    node_context = orchestrator._build_agent_node_context(context, node, {"mission_plan": {"task_id": "task_001"}}, card)

    assert node_context["message"] == "生成task_001的报告"
    assert "original_message" not in node_context
    assert "rewritten_message" not in node_context
    assert "rewrite_debug" not in node_context
    assert node_context["mission_plan"]["task_id"] == "task_001"
    assert node_context["context_policy"]["long_term_memory"] == "hook_loaded"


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
