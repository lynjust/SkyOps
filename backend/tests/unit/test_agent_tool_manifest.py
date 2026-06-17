import pytest

from app.agents.orchestrator import AgentOrchestrator
from app.llm_tools.agent_tool_manifest import can_agent_use_mcp_tool, get_agent_tool_manifest
from app.llm_tools.skills.toolchain_playbooks import get_toolchain_playbook
from app.llm_tools.tool_filter import filter_agent_cards_for_planner, select_tools_for_agent
from app.mcp.gateway import mcp_gateway
from app.orchestration.agent_protocol import list_agent_cards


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


def test_expanded_mcp_catalog_is_progressively_disclosed_by_agent() -> None:
    mission_manifest = get_agent_tool_manifest("mission_planning_agent")
    inspection_manifest = get_agent_tool_manifest("data_analysis_agent")
    safety_manifest = get_agent_tool_manifest("flight_monitor_copilot")
    general_manifest = get_agent_tool_manifest("general_chat")

    mission_tools = {tool["name"] for tool in mission_manifest["mcp_tools"]}
    inspection_tools = {tool["name"] for tool in inspection_manifest["mcp_tools"]}
    safety_tools = {tool["name"] for tool in safety_manifest["mcp_tools"]}

    assert "planning.generate_lawnmower_pattern" in mission_tools
    assert "mapping.generate_orthomosaic" in mission_tools
    assert "perception.detect_person" in inspection_tools
    assert "tracking.detect_track_loss" in safety_tools
    assert "navigation.detect_gnss_spoofing" in safety_tools
    assert general_manifest["mcp_tools"] == []


def test_tool_manifest_exposes_provider_compatible_namespaces() -> None:
    manifest = get_agent_tool_manifest("mission_planning_agent")
    tool = next(item for item in manifest["mcp_tools"] if item["name"] == "mission.build_mission_spec")

    assert tool["namespace"] == "mission"
    assert tool["provider_name"] == "skyops_mission_build_mission_spec"
    assert tool["claude_mcp_name"] == "mcp__skyops_mission__build_mission_spec"


def test_route_tool_filter_keeps_required_tools_and_limits_prompt_manifest() -> None:
    manifest = get_agent_tool_manifest("flight_monitor_copilot")
    playbook = get_toolchain_playbook("flight_monitor")
    filtered = select_tools_for_agent(
        message="监控无人机当前电量、链路和飞行风险",
        route="flight_monitor",
        agent="flight_monitor",
        manifest=manifest,
        playbook=playbook,
        max_tools=10,
    )
    names = {tool["name"] for tool in filtered["mcp_tools"]}

    assert {"drone.get_realtime_telemetry", "safety.detect_flight_risk"} <= names
    assert len(filtered["mcp_tools"]) <= 10
    assert filtered["dropped_tools_count"] > 0
    assert filtered["filter_debug"]["strategy"] == "manifest_rule_prefilter_query_tool_scorer"
    assert filtered["filter_debug"]["scorer"]["input_fields"] == ["rewritten_query", "route", "agent", "tool_name", "tool_desc"]
    assert filtered["filter_debug"]["scorer"]["prefiltered_count"] <= filtered["filter_debug"]["scorer"]["candidate_limit"]


def test_route_tool_filter_preserves_required_tools_even_when_over_budget() -> None:
    manifest = get_agent_tool_manifest("mission_planning_agent")
    playbook = get_toolchain_playbook("mission_planning")
    filtered = select_tools_for_agent(
        message="规划A区光伏巡检航线并导出QGC计划",
        route="mission_planning",
        agent="mission_planning",
        manifest=manifest,
        playbook=playbook,
        max_tools=3,
    )
    names = {tool["name"] for tool in filtered["mcp_tools"]}

    assert set(playbook.required_tools_for_agent("mission_planning")) <= names  # type: ignore[union-attr]
    assert filtered["filter_debug"]["over_budget_required"] is True


def test_planner_agent_cards_are_filtered_before_llm_dag_planning() -> None:
    cards = filter_agent_cards_for_planner(
        message="规划A区光伏巡检航线，高度80米",
        route="mission_planning",
        agent_cards=list_agent_cards(),
        max_tools=10,
    )
    mission_manifest = cards["mission_agent"]["tool_manifest"]
    names = {tool["name"] for tool in mission_manifest["mcp_tools"]}

    assert "mission.build_mission_spec" in names
    assert len(mission_manifest["mcp_tools"]) <= 10
    assert mission_manifest["dropped_tools_count"] > 0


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
