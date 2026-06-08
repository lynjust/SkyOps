from app.prompts.skyops_prompts import (
    AGENT_ROUTER_SYSTEM_PROMPT,
    ARBITRATION_SYSTEM_PROMPT,
    BOT_CHAT_SYSTEM_PROMPT,
    INTENT_TOOL_SELECTION_SYSTEM_PROMPT,
    NLG_PROMPT_TEMPLATE,
    MAIN_DAG_PLANNER_PROMPT,
    PROMPT_CHAIN_SYSTEM_PROMPT,
    SKYOPS_SAFETY_BOUNDARY,
    SUB_AGENT_TOOL_PROMPT_TEMPLATE,
)
from app.orchestration.prompt_chain import PROMPT_CHAIN_PROMPTS, build_prompt_chain_trace


def test_arbitration_prompt_has_four_labels() -> None:
    assert "A：无人机任务/执行指令" in ARBITRATION_SYSTEM_PROMPT
    assert "B：无人机使用说明/故障咨询" in ARBITRATION_SYSTEM_PROMPT
    assert "C：闲聊与百科" in ARBITRATION_SYSTEM_PROMPT
    assert "D：无意义输入" in ARBITRATION_SYSTEM_PROMPT


def test_safety_boundary_is_shared_across_prompts() -> None:
    assert SKYOPS_SAFETY_BOUNDARY in BOT_CHAT_SYSTEM_PROMPT
    assert SKYOPS_SAFETY_BOUNDARY in ARBITRATION_SYSTEM_PROMPT
    assert "安全关键动作只能识别意图，不代表执行" in INTENT_TOOL_SELECTION_SYSTEM_PROMPT
    assert "你是无人机可执行意图工具选择与槽位抽取专家" in INTENT_TOOL_SELECTION_SYSTEM_PROMPT
    assert "Mission_Set_Route({\"site\":\"A区\",\"altitude\":\"80米\",\"mission_type\":\"光伏巡检\"})" in INTENT_TOOL_SELECTION_SYSTEM_PROMPT
    assert "direct_drone_command" in AGENT_ROUTER_SYSTEM_PROMPT
    assert "route-specific TaskGraph Planner" in MAIN_DAG_PLANNER_PROMPT
    assert "主 Agent 工作流" in ARBITRATION_SYSTEM_PROMPT
    assert "Prompt chaining" in PROMPT_CHAIN_SYSTEM_PROMPT
    assert "Drone Operations Prompt Chaining Workflow" in PROMPT_CHAIN_SYSTEM_PROMPT
    assert "输出 JSON schema" in MAIN_DAG_PLANNER_PROMPT
    assert "Few-shot route calls" in AGENT_ROUTER_SYSTEM_PROMPT
    assert "检查机场和无人机是否准备完成" in AGENT_ROUTER_SYSTEM_PROMPT
    assert "电量低了建议怎么处理" in AGENT_ROUTER_SYSTEM_PROMPT
    assert "识别光伏板异常温升" in AGENT_ROUTER_SYSTEM_PROMPT


def test_nlg_template_can_be_formatted() -> None:
    text = NLG_PROMPT_TEMPLATE.format(
        safety_boundary=SKYOPS_SAFETY_BOUNDARY,
        query="马上返航",
        tool_response={"status": "approval_required"},
    )
    assert "马上返航" in text
    assert "approval_required" in text


def test_sub_agent_tool_prompt_can_be_formatted() -> None:
    text = SUB_AGENT_TOOL_PROMPT_TEMPLATE.format(
        agent_name="mission_planning",
        rewritten_query="创建 A 区光伏巡检任务",
        agent_card={"name": "mission_planning"},
        tool_manifest={"mcp_tools": ["mission.generate_coverage_route"]},
        context={"skill": {"skill_id": "solar_inspection_skill"}},
    )
    assert "mission_planning" in text
    assert "mission.generate_coverage_route" in text
    assert "不要重复调用" in text
    assert "Agent Card" in text
    assert "输出 JSON schema" in text


def test_prompt_chain_trace_exposes_stage_gates_without_prompt_bodies() -> None:
    trace = build_prompt_chain_trace(
        original_message="马上返航",
        rewritten_message="马上返航",
        orchestration_plan={
            "task_graph": {
                "graph_id": "skyops_direct_drone_command_single",
                "route": "direct_drone_command",
                "nodes": [{"id": "direct_drone_command", "agent_card": {"name": "command_agent"}}],
            }
        },
        route_decision={"route": "direct_drone_command", "arbitration_label": "A", "source": "rules", "reason": "test"},
        result={"tool": {"status": "approval_required", "approval_id": "appr_001"}, "_agent_results": [{"agent": "direct_drone_command"}]},
        final_nlg_debug={"used": False, "reason": "fallback"},
        rewrite_debug={"used": True, "cost_ms": 1.0},
    )

    assert trace["pattern"] == "prompt_chaining"
    assert [stage["id"] for stage in trace["stages"]] == [
        "rewrite",
        "arbitration",
        "route",
        "task_graph",
        "sub_agent_tasks",
        "result_gate",
        "final_nlg",
    ]
    assert trace["approval_required"] is True
    assert trace["stages"][0]["prompt_ref"] == "REWRITE_SYSTEM_PROMPT"
    assert trace["stages"][0]["calls_llm"] is True
    assert "你是 SkyOps" not in str(trace)
    assert "rewrite" in PROMPT_CHAIN_PROMPTS
