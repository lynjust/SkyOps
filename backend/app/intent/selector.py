"""LLM function-call intent selection and clarification policy."""

from __future__ import annotations

import json
import os
from typing import Any

from app.config import load_settings
from app.intent.schema import ClarificationRequest
from app.intent.slot_extractor import extract_slots_from_query
from app.llm_client import chat_completion, tool_calls as extract_tool_calls
from app.llm_tools.tool_registry import openai_intent_tools_for_names
from app.prompts.skyops_prompts import INTENT_TOOL_SELECTION_SYSTEM_PROMPT

AMBIGUOUS_CLARIFICATIONS: list[tuple[list[str], list[str], ClarificationRequest]] = [
    (
        ["保存", "存一下"],
        ["图像", "图片", "照片", "任务", "航线", "报告"],
        ClarificationRequest(
            question="你是要保存任务/航线，还是保存当前图像？",
            options=["保存任务/航线", "保存当前图像"],
            reason="保存目标不明确。",
        ),
    ),
    (
        ["转过去", "转到", "转向", "转"],
        ["左", "右", "目标方向", "A区", "B区"],
        ClarificationRequest(
            question="你是要调整无人机航向，还是让云台/相机转向目标？",
            options=["调整无人机航向", "调整云台/相机"],
            reason="转向对象不明确。",
        ),
    ),
    (
        ["处理一下", "处置一下", "处理"],
        ["低电量", "失联", "告警", "异常", "返航", "降落"],
        ClarificationRequest(
            question="请确认要处理的异常类型和期望动作，例如返航建议、降落审批或仅查看处置流程。",
            options=["给出处置建议", "创建审批请求"],
            reason="处置目标和动作边界不明确。",
        ),
    ),
]


def detect_clarification(query: str, candidates: list[str]) -> ClarificationRequest | None:
    """Return clarification prompt for ambiguous executable wording."""

    if not query.strip():
        return ClarificationRequest(question="请补充要操作的无人机、任务或查询内容。", reason="输入为空。")
    if candidates == ["Unknown"]:
        return None
    for include_any, exclude_any, clarification in AMBIGUOUS_CLARIFICATIONS:
        if any(word in query for word in include_any) and not any(word in query for word in exclude_any):
            return clarification
    if len([candidate for candidate in candidates if candidate != "Unknown"]) >= 3 and all(word not in query for word in ["马上", "立即", "执行", "开始", "查询", "检查"]):
        return ClarificationRequest(
            question="这条指令可能对应多个无人机动作，请补充具体对象或动作。",
            options=[candidate for candidate in candidates if candidate != "Unknown"][:3],
            reason="候选意图过多且缺少明确动作边界。",
        )
    return None


def tools_for_candidates(candidates: list[str], allowed_function_tools: list[dict[str, Any]] | None = None) -> list[dict[str, Any]]:
    """Filter OpenAI-compatible function tools down to recalled candidates."""

    return openai_intent_tools_for_names(candidates, allowed_function_tools)


def rank_candidates_for_query(query: str, candidates: list[str]) -> list[str]:
    """Deterministically re-rank ambiguous local candidates when LLM is unavailable."""

    ranked = list(candidates)

    def promote(function_name: str) -> None:
        if function_name in ranked:
            ranked.remove(function_name)
            ranked.insert(0, function_name)

    if "降落" in query or "落地" in query or "落下来" in query:
        promote("Drone_Land")
    if any(word in query for word in ["返航", "返回起飞点", "回起飞点", "回家"]):
        promote("Drone_Return_Home")
    if ("升空" in query and any(unit in query for unit in ["米", "m", "M"])) or any(word in query for word in ["上升", "升高", "抬高", "向上飞"]):
        promote("Drone_Ascend")
    if any(word in query for word in ["下降", "降低", "下沉", "向下飞"]):
        promote("Drone_Descend")
    if any(word in query for word in ["左转", "右转", "向左转", "向右转", "转到", "调整航向"]):
        promote("Drone_Turn")
    if any(word in query for word in ["停止录像", "结束录像", "停止录制", "关闭录像", "录像结束", "退出录像模式", "停录"]):
        promote("Camera_Stop_Record")
    if any(word in query for word in ["开始录像", "开始录", "录制"]) and not any(word in query for word in ["停止", "结束", "关闭", "退出"]):
        promote("Camera_Start_Record")
    if any(word in query for word in ["拍照", "拍一张", "截图", "抓拍", "拍摄"]):
        promote("Camera_Take_Photo")
    if "云台" in query:
        promote("Gimbal_Control")
    if any(word in query for word in ["变焦", "拉近", "拉远", "放大", "缩小", "焦距"]):
        promote("Camera_Zoom")
    if any(word in query for word in ["开始执行", "执行当前", "开始任务", "执行任务", "开始巡航"]):
        promote("Mission_Start_Cruise")
    if any(word in query for word in ["保存", "存一下", "草稿"]) and not any(word in query for word in ["图像", "图片", "照片", "截图"]):
        promote("Mission_Save")
    if any(word in query for word in ["设置航线", "设置航点", "规划", "航线", "巡检任务", "巡逻路线", "测绘航线"]):
        promote("Mission_Set_Route")
    return ranked


def choose_intent_with_tools(
    query: str,
    candidates: list[str],
    allowed_function_tools: list[dict[str, Any]] | None = None,
    timeout: float = 80.0,
) -> tuple[str, dict[str, str], list[dict[str, Any]] | None, dict[str, Any]]:
    """Choose exactly one intent function and extract slots."""

    settings = load_settings()
    ranked_candidates = rank_candidates_for_query(query, candidates)
    now_tools = tools_for_candidates(ranked_candidates, allowed_function_tools)
    fallback_func = ranked_candidates[0] if ranked_candidates else "Unknown"
    if not now_tools:
        return fallback_func, extract_slots_from_query(fallback_func, query), None, {"llm_error": None, "selection_used_llm": False}
    if os.getenv("SKYOPS_DISABLE_NLU_LLM", "false").lower() in {"1", "true", "yes", "on"}:
        return fallback_func, extract_slots_from_query(fallback_func, query), None, {"llm_error": "disabled_by_env", "selection_used_llm": False}
    if not settings.llm.api_key or not settings.llm.base_url:
        return fallback_func, extract_slots_from_query(fallback_func, query), None, {"llm_error": "llm_not_configured", "selection_used_llm": False}

    result = chat_completion(
        messages=[
            {"role": "system", "content": INTENT_TOOL_SELECTION_SYSTEM_PROMPT},
            {"role": "user", "content": query},
        ],
        purpose="intent_selection",
        tools=now_tools,
        timeout=timeout,
        temperature=0,
    )
    if not result.used:
        return fallback_func, extract_slots_from_query(fallback_func, query), None, {"llm_error": result.error, "selection_used_llm": False, "selection_debug": result.model_dump()}

    calls = extract_tool_calls(result.payload)
    func_name = fallback_func
    slots: dict[str, str] = {}
    if calls:
        first_call = calls[0]
        function_info = first_call.get("function", {})
        func_name = function_info.get("name", fallback_func)
        raw_args = function_info.get("arguments", {})
        if isinstance(raw_args, str):
            try:
                parsed_args = json.loads(raw_args)
            except json.JSONDecodeError:
                parsed_args = {}
        else:
            parsed_args = raw_args
        if isinstance(parsed_args, dict):
            slots = {
                str(key): str(value)
                for key, value in parsed_args.items()
                if value not in (None, "", {}, []) and not isinstance(value, (dict, list))
            }
    if not slots:
        slots = extract_slots_from_query(func_name, query)
    return func_name, slots, calls, {"llm_error": None, "selection_used_llm": True, "selection_debug": result.model_dump()}
