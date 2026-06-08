import pytest

from app.agents.orchestrator import AgentOrchestrator
from app.llm_tools.agent_tool_manifest import can_agent_use_mcp_tool, get_agent_tool_manifest
from app.mcp.gateway import mcp_gateway


def test_agent_manifest_contains_function_and_mcp_tools_without_duplicate_semantics() -> None:
    manifest = get_agent_tool_manifest("direct_drone_command")
    function_names = {tool["function"]["name"] for tool in manifest["nlu_intent_tools"]}
    mcp_names = {tool["name"] for tool in manifest["mcp_tools"]}

    assert "Drone_Return_Home" in function_names
    assert "drone.execute_guarded_command" in mcp_names
    assert manifest["canonical_mappings"]["Drone_Return_Home"] == "drone.execute_guarded_command"
    assert "classifiers only" in manifest["dedupe_rule"]


def test_agent_manifest_enforces_known_agent_tool_scope() -> None:
    assert can_agent_use_mcp_tool("mission_planning_agent", "mission.generate_coverage_route")
    assert can_agent_use_mcp_tool("mission_planning_agent", "mission.build_mission_spec")
    assert can_agent_use_mcp_tool("mission_planning_agent", "qgc.plan.export_plan_file")
    assert can_agent_use_mcp_tool("mission_planning_agent", "mission.validate_mission_items")
    assert not can_agent_use_mcp_tool("mission_planning_agent", "media.run_defect_detection")


def test_mission_agent_manifest_exposes_plan_first_tools_to_llm_subagents() -> None:
    manifest = get_agent_tool_manifest("mission_planning_agent")
    mcp_names = {tool["name"] for tool in manifest["mcp_tools"]}
    canonical_names = {tool["name"] for tool in manifest["canonical_tools"]}

    assert "mission.spec" in canonical_names
    assert "mission.survey_grid" in canonical_names
    assert "mission.qgc_plan_export" in canonical_names
    assert {"mission.build_mission_spec", "mission.generate_survey_grid", "qgc.plan.export_plan_file"} <= mcp_names


@pytest.mark.asyncio
async def test_mcp_gateway_blocks_tool_outside_agent_manifest() -> None:
    result = await mcp_gateway.call_tool("mission_planning_agent", "media.run_defect_detection", {})
    assert result.status == "blocked"
    assert "not in the manifest" in (result.message or "")


def test_main_agent_context_rewrites_without_forcing_skill_selection() -> None:
    orchestrator = AgentOrchestrator()
    context = orchestrator._prepare_main_agent_context(
        {
            "message": "创建光伏巡检任务",
            "original_message": "创建光伏巡检任务",
            "memory": {},
            "user_id": "operator_001",
        }
    )
    assert "skill" not in context
    assert "site_id" not in context
    assert context["rewritten_message"] == "创建光伏巡检任务"


def test_skill_context_is_attached_only_after_operational_route() -> None:
    orchestrator = AgentOrchestrator()
    context = orchestrator._attach_skill_context({"message": "创建光伏巡检任务"}, "mission_planning")

    assert context["skill"]["skill_id"] == "solar_inspection_skill"
    assert context["site_id"] == "solar_site_A"
    assert context["skill_selection"] == "post_route_hint"


def test_skill_context_is_skipped_for_general_chat() -> None:
    orchestrator = AgentOrchestrator()
    context = orchestrator._attach_skill_context({"message": "你好"}, "general_chat")

    assert context["skill"] is None
    assert context["skill_selection"] == "skipped_general_chat"
