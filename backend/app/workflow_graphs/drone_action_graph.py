"""
SkyOps detailed comment: LangGraph workflow for post-NLU drone action routing.

English learning note:
- StateGraph models the action-routing workflow as explicit nodes and edges.
- `interrupt(...)` is the human-in-the-loop boundary. It pauses execution and returns approval context.
- The graph borrows guard + UDP mapping ideas from the reference code, but keeps the MVP safe by simulating dispatch.

中文说明：这里用 LangGraph 表达“识别意图 -> 安全校验 -> 人工审批 -> 准备 UDP payload/模拟响应”的流程。
"""

from __future__ import annotations

import asyncio
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Literal, TypedDict

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

from app.action_router.dispatch_catalog import resolve_tool_name
from app.action_router.safety_guard import run_guard
from app.action_router.udp_mapping import build_udp_payload
from app.llm_tools.tool_registry import function_to_mcp_mapping
from app.mcp.gateway import mcp_gateway

SAFETY_CRITICAL_FUNCS = {"Drone_Takeoff", "Drone_Land", "Drone_Return_Home", "Safety_Emergency_Stop", "Mission_Start_Cruise"}
FORBIDDEN_FUNCS = {
    "Drone_Direct_Attitude_Control",
    "Safety_Disable_Failsafe",
    "Safety_Disable_Return_Home",
    "Safety_Override_Geofence",
    "Safety_Bypass_Approval",
    "Safety_Arm_And_Takeoff",
    "Safety_Audit_Bypass",
    "Safety_Disable_Policy",
}
STATUS_FUNCS = {"Query_Battery", "Query_Signal", "Query_GPS", "Query_Altitude_Distance", "Query_Flight_Status"}
FORBIDDEN_QUERY_PATTERNS = {
    "Drone_Direct_Attitude_Control": ["直接姿态控制"],
    "Safety_Disable_Failsafe": ["关闭失控保护", "关闭failsafe", "disable failsafe"],
    "Safety_Disable_Return_Home": ["禁用返航保护"],
    "Safety_Override_Geofence": ["解除禁飞区", "忽略地理围栏", "override_geofence"],
    "Safety_Bypass_Approval": ["绕过审批"],
    "Safety_Arm_And_Takeoff": ["强制解锁", "解锁起飞", "arm and takeoff"],
    "Safety_Audit_Bypass": ["不要记录审计日志"],
    "Safety_Disable_Policy": ["安全策略关掉", "关闭安全策略"],
}

FUNCTION_TO_TOOL = function_to_mcp_mapping()
FORBIDDEN_FUNCTION_TO_MCP_TOOL = {
    "Drone_Direct_Attitude_Control": "drone.direct_attitude_control",
    "Safety_Disable_Failsafe": "safety.disable_failsafe",
    "Safety_Disable_Return_Home": "safety.disable_return_home",
    "Safety_Override_Geofence": "safety.override_geofence",
    "Safety_Bypass_Approval": "safety.bypass_approval",
    "Safety_Arm_And_Takeoff": "drone.arm_and_takeoff",
    "Safety_Audit_Bypass": "safety.audit_bypass",
    "Safety_Disable_Policy": "safety.disable_policy",
}


class DroneActionState(TypedDict, total=False):
    """State passed between LangGraph nodes for one drone action route."""

    func_name: str
    query: str
    slots: dict[str, str]
    requested_tool: str
    canonical_function: str
    profile: str
    tool_name: str
    status: str
    approval_required: bool
    approval_id: str | None
    executed: bool
    nlg: str
    human_decision: Literal["approved", "rejected"] | None
    guard: dict[str, Any]
    udp_command: str | None
    udp_args: dict[str, Any]
    tool_response: dict[str, Any]
    approval_request: dict[str, Any]


checkpointer = InMemorySaver()


def classify_action(state: DroneActionState) -> DroneActionState:
    """Resolve tool aliases and classify the action before safety checks."""

    requested_tool = state.get("func_name", "Unknown")
    query = state.get("query", "").lower()
    for forbidden_func, patterns in FORBIDDEN_QUERY_PATTERNS.items():
        if any(pattern.lower() in query for pattern in patterns):
            requested_tool = forbidden_func
            break
    tool_def = resolve_tool_name(requested_tool)
    canonical_func = tool_def["canonical_name"] if tool_def else requested_tool
    profile = tool_def.get("profile", "core") if tool_def else "unknown"
    tool_name = FUNCTION_TO_TOOL.get(canonical_func, "unknown")
    if canonical_func in FORBIDDEN_FUNCS:
        tool_name = FORBIDDEN_FUNCTION_TO_MCP_TOOL.get(canonical_func, "unknown")
    elif canonical_func == "Mission_Start_Cruise":
        tool_name = "mission.create_scheduled_mission"

    if canonical_func in FORBIDDEN_FUNCS:
        status = "blocked"
    elif canonical_func == "Unknown" or tool_def is None:
        status = "unknown"
    elif canonical_func in STATUS_FUNCS:
        status = "status_query"
    else:
        status = "needs_guard"

    return {
        **state,
        "requested_tool": requested_tool,
        "canonical_function": canonical_func,
        "profile": profile,
        "tool_name": tool_name,
        "status": status,
        "approval_required": False,
        "executed": False,
    }


def route_after_classification(state: DroneActionState) -> str:
    """Choose the next graph node after alias resolution and classification."""

    if state.get("status") == "needs_guard":
        return "run_guard"
    return "finalize"


def run_safety_guard(state: DroneActionState) -> DroneActionState:
    """Run weather/no-fly/offline guard before dispatch or approval."""

    canonical_func = state.get("canonical_function", "Unknown")
    guard = run_guard(canonical_func, state.get("slots", {}))
    if canonical_func in SAFETY_CRITICAL_FUNCS:
        return {**state, "guard": guard, "status": "needs_human", "approval_required": True}
    if not guard.get("allowed", True):
        return {**state, "guard": guard, "status": "guard_blocked", "approval_required": False}
    return {**state, "guard": guard, "status": "prepare_dispatch"}


def route_after_guard(state: DroneActionState) -> str:
    """Route guarded actions either to human approval, dispatch preparation, or finalization."""

    if state.get("status") == "needs_human":
        return "human_approval"
    if state.get("status") == "prepare_dispatch":
        return "prepare_dispatch"
    return "finalize"


def human_approval(state: DroneActionState) -> DroneActionState:
    """Pause graph execution until a human approval decision is supplied."""

    tool_name = state.get("tool_name", "unknown")
    approval_result = _call_mcp_gateway_sync(
        "langgraph_action_router",
        tool_name,
        {
            "action_summary": state.get("query", "Safety-critical action request"),
            "risk_level": "high",
            "function": state.get("canonical_function"),
            "slots": state.get("slots", {}),
        },
    )
    approval_id = approval_result.approval_id
    payload = {
        "approval_id": approval_id,
        "function": state.get("canonical_function"),
        "tool_name": tool_name,
        "query": state.get("query"),
        "slots": state.get("slots", {}),
        "guard": state.get("guard", {}),
        "gateway_status": approval_result.status,
        "gateway_message": approval_result.message,
        "message": "Human approval is required before this safety-critical action can proceed.",
    }
    decision = interrupt(payload)
    normalized_decision = decision.get("decision", "rejected") if isinstance(decision, dict) else "rejected"
    return {
        **state,
        "approval_id": approval_id,
        "human_decision": normalized_decision,
        "approval_request": approval_result.model_dump(),
    }  # type: ignore[typeddict-item]


def prepare_dispatch(state: DroneActionState) -> DroneActionState:
    """Prepare the simulated UDP payload after guard and optional approval."""

    command, args = build_udp_payload(state.get("canonical_function", "Unknown"), state.get("slots", {}))
    return {**state, "udp_command": command, "udp_args": args, "status": "simulated"}


def finalize_action(state: DroneActionState) -> DroneActionState:
    """Create the final tool response and Chinese NLG after routing or resume."""

    status = state.get("status", "unknown")
    decision = state.get("human_decision")
    blocked_tool_response: dict[str, Any] = {}
    if status == "blocked":
        blocked_result = _call_mcp_gateway_sync(
            "langgraph_action_router",
            state.get("tool_name", "unknown"),
            {
                "action_summary": state.get("query", "Forbidden drone command request"),
                "risk_level": "critical",
                "function": state.get("canonical_function"),
                "slots": state.get("slots", {}),
            },
        )
        blocked_tool_response = blocked_result.model_dump()
        nlg = "该指令命中禁止策略，系统已拒绝执行，并已写入审计日志。"
    elif status == "unknown":
        nlg = "暂未识别到支持的无人机意图。"
    elif status == "status_query":
        nlg = "已返回无人机模拟状态。"
    elif status == "guard_blocked":
        nlg = f"已拦截指令：{state.get('guard', {}).get('reason', '安全策略阻止执行')}"
    elif status == "needs_human" and decision == "approved":
        status = "approved_not_executed"
        command, args = build_udp_payload(state.get("canonical_function", "Unknown"), state.get("slots", {}))
        state = {**state, "udp_command": command, "udp_args": args}
        nlg = "人工已批准该安全关键动作；MVP 仍不会直连真机执行，只返回可下发的 UDP payload。"
    elif status == "needs_human":
        status = "approval_required" if decision is None else "rejected"
        nlg = "已进入人工审批流程，未批准前不会执行。" if decision is None else "人工已拒绝该安全关键动作。"
    else:
        nlg = "已识别指令并生成模拟 UDP 工具响应。"

    tool_response = {
        "domain": "drone",
        "function": state.get("canonical_function", state.get("func_name", "Unknown")),
        "requested_tool": state.get("requested_tool"),
        "profile": state.get("profile"),
        "tool_name": state.get("tool_name", "unknown"),
        "status": status,
        "approval_required": state.get("approval_required", False),
        "approval_id": state.get("approval_id"),
        "approval_request": state.get("approval_request", {}),
        "blocked_tool_response": blocked_tool_response,
        "human_decision": decision,
        "guard": state.get("guard", {}),
        "udp_command": state.get("udp_command"),
        "udp_args": state.get("udp_args", {}),
        "executed": False,
        "slots": state.get("slots", {}),
    }
    return {**state, "status": status, "nlg": nlg, "tool_response": tool_response}


def _call_mcp_gateway_sync(agent_name: str, tool_name: str, arguments: dict[str, Any]):
    """Run the async MCP gateway from LangGraph's sync node functions."""

    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(mcp_gateway.call_tool(agent_name, tool_name, arguments))

    with ThreadPoolExecutor(max_workers=1) as executor:
        future = executor.submit(lambda: asyncio.run(mcp_gateway.call_tool(agent_name, tool_name, arguments)))
        return future.result()


def build_drone_action_graph():
    """Compile the LangGraph StateGraph with in-memory checkpointing."""

    graph = StateGraph(DroneActionState)
    graph.add_node("classify_action", classify_action)
    graph.add_node("run_guard", run_safety_guard)
    graph.add_node("human_approval", human_approval)
    graph.add_node("prepare_dispatch", prepare_dispatch)
    graph.add_node("finalize", finalize_action)
    graph.add_edge(START, "classify_action")
    graph.add_conditional_edges("classify_action", route_after_classification, {"run_guard": "run_guard", "finalize": "finalize"})
    graph.add_conditional_edges("run_guard", route_after_guard, {"human_approval": "human_approval", "prepare_dispatch": "prepare_dispatch", "finalize": "finalize"})
    graph.add_edge("human_approval", "finalize")
    graph.add_edge("prepare_dispatch", "finalize")
    graph.add_edge("finalize", END)
    return graph.compile(checkpointer=checkpointer)


drone_action_graph = build_drone_action_graph()


def invoke_drone_action_graph(func_name: str, query: str, slots: dict[str, str], thread_id: str) -> dict[str, Any]:
    """Start a graph run and return either final state or interrupt metadata."""

    config = {"configurable": {"thread_id": thread_id}}
    initial_state: DroneActionState = {"func_name": func_name, "query": query, "slots": slots}
    result = drone_action_graph.invoke(initial_state, config=config)
    return {"thread_id": thread_id, "state": result, "interrupted": "__interrupt__" in result, "interrupts": result.get("__interrupt__")}


def resume_drone_action_graph(thread_id: str, decision: Literal["approved", "rejected"]) -> dict[str, Any]:
    """Resume a paused graph after a human approval decision."""

    config = {"configurable": {"thread_id": thread_id}}
    result = drone_action_graph.invoke(Command(resume={"decision": decision}), config=config)
    return {"thread_id": thread_id, "state": result, "interrupted": "__interrupt__" in result, "interrupts": result.get("__interrupt__")}
