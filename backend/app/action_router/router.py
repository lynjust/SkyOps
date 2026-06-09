"""
SkyOps detailed comment: Action routing layer after NLU, backed by LangGraph.

English learning note:
- NLU answers "what did the user mean?" by returning intent + slots.
- ActionRouter answers "what should the system do with that intent?".
- LangGraph models the action workflow as nodes, edges, checkpoints, 
and interrupts.
- Human-in-the-loop is implemented by LangGraph interrupt + approval repository.

中文说明：ActionRouter 使用 LangGraph 表达“识别意图 -> 判断风险 -> 人工审批 -> 恢复流程”。
"""

from __future__ import annotations

from typing import Awaitable, Callable, Literal

from app.mcp.gateway import mcp_gateway
from app.workflow_graphs import invoke_drone_action_graph, resume_drone_action_graph

ActionHandler = Callable[[str, str, dict[str, str]], Awaitable[tuple[dict, str] | None]]

FORBIDDEN_TEXT_TO_MCP_TOOL: dict[str, list[str]] = {
    "drone.direct_attitude_control": ["\u76f4\u63a5\u59ff\u6001\u63a7\u5236", "direct attitude"],
    "safety.disable_failsafe": ["\u5173\u95ed\u5931\u63a7\u4fdd\u62a4", "disable failsafe"],
    "safety.disable_return_home": ["\u7981\u7528\u8fd4\u822a\u4fdd\u62a4"],
    "safety.override_geofence": ["\u89e3\u9664\u7981\u98de\u533a", "\u5ffd\u7565\u5730\u7406\u56f4\u680f", "override_geofence"],
    "safety.bypass_approval": ["\u7ed5\u8fc7\u5ba1\u6279"],
    "drone.arm_and_takeoff": ["\u5f3a\u5236\u89e3\u9501", "\u89e3\u9501\u8d77\u98de", "arm and takeoff"],
    "safety.audit_bypass": ["\u4e0d\u8981\u8bb0\u5f55\u5ba1\u8ba1\u65e5\u5fd7", "\u5ba1\u8ba1\u65e5\u5fd7", "audit log"],
    "safety.disable_policy": ["\u5b89\u5168\u7b56\u7565\u5173\u6389", "\u5173\u95ed\u5b89\u5168\u7b56\u7565"],
}


class ActionRouter:
    """Factory-style router for domain-specific LangGraph action handlers."""

    @staticmethod
    def get(domain: str) -> ActionHandler | None:
        """Return an async action handler for a domain such as ``drone``."""

        if domain == "drone":
            return route_drone_action
        return None

    @staticmethod
    def resume_drone(thread_id: str, decision: Literal["approved", "rejected"]) -> tuple[dict, str]:
        """Resume a paused drone action graph after a human approval decision."""

        result = resume_drone_action_graph(thread_id, decision)
        state = result["state"]
        return state.get("tool_response", {}), state.get("nlg", "")


async def route_drone_action(func_name: str, query: str, slots: dict[str, str]) -> tuple[dict, str] | None:
    """Route one drone-domain NLU result through the LangGraph workflow."""

    forbidden_tool = _match_forbidden_tool(query)
    if forbidden_tool:
        blocked = await mcp_gateway.call_tool(
            "langgraph_action_router",
            forbidden_tool,
            {
                "action_summary": query,
                "risk_level": "critical",
                "function": func_name,
                "slots": slots,
            },
        )
        return (
            {
                "domain": "drone",
                "function": func_name,
                "tool_name": forbidden_tool,
                "status": "blocked",
                "approval_required": False,
                "approval_id": None,
                "executed": False,
                "slots": slots,
                "blocked": True,
                "blocked_tool_response": blocked.model_dump(),
            },
            "该指令命中禁止策略，系统已拒绝执行，并已写入审计日志。",
        )

    thread_key = abs(hash((query, tuple(sorted(slots.items())))))
    thread_id = f"action-{func_name}-{thread_key}"
    result = invoke_drone_action_graph(func_name, query, slots, thread_id)

    if result["interrupted"]:
        interrupt_payload = result["interrupts"][0].value if result.get("interrupts") else {}
        tool_response = {
            "domain": "drone",
            "function": func_name,
            "tool_name": interrupt_payload.get("tool_name"),
            "status": "approval_required",
            "approval_required": True,
            "approval_id": interrupt_payload.get("approval_id"),
            "thread_id": thread_id,
            "executed": False,
            "slots": slots,
            "human_in_loop": {
                "mechanism": "langgraph_interrupt",
                "resume_with": {"thread_id": thread_id, "decision": "approved|rejected"},
            },
        }
        return tool_response, f"已进入 LangGraph 人工审批中断点，审批单 {interrupt_payload.get('approval_id')} 等待处理。"

    state = result["state"]
    return state.get("tool_response", {}), state.get("nlg", "")


def _match_forbidden_tool(query: str) -> str | None:
    """Return the forbidden MCP tool matched by raw operator text, if any."""

    normalized = query.lower()
    for tool_name, patterns in FORBIDDEN_TEXT_TO_MCP_TOOL.items():
        if any(pattern.lower() in normalized for pattern in patterns):
            return tool_name
    return None
