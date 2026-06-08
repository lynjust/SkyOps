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

from app.workflow_graphs import invoke_drone_action_graph, resume_drone_action_graph

ActionHandler = Callable[[str, str, dict[str, str]], Awaitable[tuple[dict, str] | None]]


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