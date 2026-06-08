"""Tests for structured intent selection and route-scoped tool manifests."""

from app.intent import predict_intent
from app.llm_tools.agent_tool_manifest import get_agent_tool_manifest


def test_predict_intent_returns_structured_object_with_recall_evidence() -> None:
    prediction = predict_intent("电量低了，马上返航", trace_id="intent-structured-test")

    assert prediction.status == "selected"
    assert prediction.function == "Drone_Return_Home"
    assert prediction.intent_id == "1008"
    assert prediction.display_name == "返航"
    assert prediction.slots["reason"] == "电量低了，马上"
    assert any(candidate.function == "Drone_Return_Home" and "返航" in candidate.matched_keywords for candidate in prediction.recall_candidates)


def test_predict_intent_requires_clarification_for_ambiguous_save() -> None:
    prediction = predict_intent("保存一下", trace_id="intent-clarification-test")

    assert prediction.status == "clarification_required"
    assert prediction.function == "Unknown"
    assert prediction.clarification is not None
    assert "保存任务" in prediction.clarification.question


def test_local_tiebreakers_prefer_specific_action_words() -> None:
    examples = {
        "申请降落到起飞点": "Drone_Land",
        "升空10米": "Drone_Ascend",
        "向左转": "Drone_Turn",
        "停止录像": "Camera_Stop_Record",
        "返回起飞点": "Drone_Return_Home",
    }
    for query, expected in examples.items():
        prediction = predict_intent(query, trace_id=f"intent-tiebreak-{expected}")
        assert prediction.function == expected


def test_command_agent_manifest_excludes_cross_route_tools() -> None:
    manifest = get_agent_tool_manifest("direct_drone_command")
    tool_names = {tool["function"]["name"] for tool in manifest["nlu_intent_tools"]}

    assert "Drone_Return_Home" in tool_names
    assert "Camera_Stop_Record" in tool_names
    assert "Report_Generate" not in tool_names
    assert "Fleet_Dispatch" not in tool_names
