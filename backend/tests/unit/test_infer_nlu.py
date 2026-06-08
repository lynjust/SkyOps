"""Tests for the standalone Chinese NLU inference helpers and LangGraph ActionRouter."""

import pytest

from app.action_router import ActionRouter
from app.infer_support import intent_to_ids, parse_legacy_nlu, predict_nlu
from app.repositories.in_memory import audit_repo


def test_predict_nlu_recalls_return_home_without_llm_key() -> None:
    nlu, debug = predict_nlu("电量低了，马上返航", trace_id="test_trace")
    intent, slots = parse_legacy_nlu(nlu)
    intent_id, func_name = intent_to_ids(intent)
    assert intent == "返航"
    assert intent_id == "1008"
    assert func_name == "Drone_Return_Home"
    assert "Drone_Return_Home" in debug["candidates"]
    assert slots["reason"] == "电量低了，马上"


def test_predict_nlu_extracts_mission_route_slots() -> None:
    nlu, debug = predict_nlu("规划A区光伏巡检航线，高度80米", trace_id="test_trace")
    intent, slots = parse_legacy_nlu(nlu)
    assert intent == "设置航线"
    assert slots["site"] == "A区"
    assert slots["altitude"] == "80米"
    assert slots["mission_type"] == "光伏巡检"
    assert "Mission_Set_Route" in debug["candidates"]


@pytest.mark.asyncio
async def test_action_router_interrupts_for_return_home_and_resumes() -> None:
    handler = ActionRouter.get("drone")
    assert handler is not None
    tool_response, nlg = await handler("Drone_Return_Home", "电量低了，马上返航", {})
    assert tool_response["status"] == "approval_required"
    assert tool_response["approval_required"] is True
    assert tool_response["executed"] is False
    assert tool_response["approval_id"].startswith("appr_")
    assert tool_response["thread_id"].startswith("action-")
    assert tool_response["human_in_loop"]["mechanism"] == "langgraph_interrupt"
    assert any(log.tool_name == "drone.execute_guarded_command" and log.approval_id == tool_response["approval_id"] for log in audit_repo.list())
    assert "审批" in nlg

    resumed_tool, resumed_nlg = ActionRouter.resume_drone(tool_response["thread_id"], "approved")
    assert resumed_tool["status"] == "approved_not_executed"
    assert resumed_tool["approval_request"]["status"] == "approval_required"
    assert resumed_tool["human_decision"] == "approved"
    assert resumed_tool["executed"] is False
    assert "批准" in resumed_nlg
