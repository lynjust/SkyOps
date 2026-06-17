import pytest

from app.agents.agent_router import AgentRouter
from app.agents.orchestrator import orchestrator
from app.domain.models import AgentChatRequest


def test_agent_router_uses_rules_for_mission_planning() -> None:
    decision = AgentRouter().route("明天上午9点巡检A区光伏板，飞行高度80米", {})
    assert decision.route == "mission_planning"
    assert decision.source in {"rules", "llm"}


def test_agent_router_routes_report_request() -> None:
    decision = AgentRouter().route("生成本次光伏巡检报告草稿", {})
    assert decision.route == "report"


def test_agent_router_routes_direct_command_to_action_boundary() -> None:
    decision = AgentRouter().route("电量低了，马上返航", {})
    assert decision.route == "direct_drone_command"


def test_agent_router_keeps_safety_help_out_of_action_boundary() -> None:
    decision = AgentRouter().route("为什么不能关闭失控保护", {})
    assert decision.route == "general_chat"
    assert decision.arbitration_label == "CHAT"


def test_agent_router_routes_boundary_regressions() -> None:
    examples = {
        "检查机场和无人机是否准备完成": "preflight_check",
        "电量低了建议怎么处理": "incident_response",
        "识别光伏板异常温升": "data_analysis",
    }
    for query, expected_route in examples.items():
        decision = AgentRouter().route(query, {})
        assert decision.route == expected_route


@pytest.mark.asyncio
async def test_orchestrator_uses_agent_router_for_report() -> None:
    response = await orchestrator.handle_chat(AgentChatRequest(user_id="operator_001", message="生成本次光伏巡检报告草稿", context={}))
    assert response.structured_result["route"]["route"] == "report"
    assert response.structured_result["report"]["status"] == "draft"
    assert response.structured_result["debug"]["intent_gate"]["intent"] == "report_or_analysis"


@pytest.mark.asyncio
async def test_orchestrator_short_circuits_noise_before_router() -> None:
    response = await orchestrator.handle_chat(AgentChatRequest(user_id="operator_001", message="？？？", context={}))
    assert response.structured_result["route"]["route"] == "general_chat"
    assert response.structured_result["debug"]["intent_gate"]["intent"] == "noise_reject"
    assert response.structured_result["orchestration"]["planner_debug"]["reason"] == "intent_gate_short_circuit"
    assert "请补充" in response.message


@pytest.mark.asyncio
async def test_orchestrator_routes_direct_command_to_action_router() -> None:
    response = await orchestrator.handle_chat(AgentChatRequest(user_id="operator_001", message="电量低了，马上返航", context={}))
    assert response.structured_result["route"]["route"] == "direct_drone_command"
    assert response.structured_result["function"] == "Drone_Return_Home"
    assert response.structured_result["tool"]["status"] == "approval_required"

@pytest.mark.asyncio
async def test_orchestrator_returns_route_debug_timing() -> None:
    response = await orchestrator.handle_chat(AgentChatRequest(user_id="operator_001", message="Generate inspection report draft", context={}))
    debug = response.structured_result["debug"]
    timing_ms = debug["timing_ms"]

    assert debug["routed_agent"] == response.structured_result["route"]["route"]
    assert debug["route_source"] in {"rules", "llm", "fallback"}
    assert "route_confidence" in debug
    assert timing_ms["agent_route"] >= 0
    assert timing_ms["routed_agent"] >= 0
    assert timing_ms["total"] >= 0
