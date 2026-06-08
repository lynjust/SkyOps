# -*- coding: utf-8 -*-
# --------------------------------------------
# Project: SkyOps Agent NLU inference service
# Copyright: luoyi / SkyOps MVP
# Generated: 2026-05
# --------------------------------------------
"""
SkyOps detailed comment: Standalone NLU inference API for drone ground-station commands.

English learning note:
- NLU lives in ``app/infer_support.py`` and outputs intent + slots only.
- NLU intent schemas are exposed through ``tool_registry.py`` for LLM function calling.
- MCP tools live in ``app/llm_tools/mcp_tools`` and describe backend capabilities guarded by policy.
- Skills live in ``app/llm_tools/skills`` and describe domain playbooks such as solar inspection.
- ActionRouter lives in ``app/action_router`` and maps NLU results to LangGraph workflows.

中文说明：infer.py 面向中文无人机指令识别，输出意图、槽位、函数名、审批信息和模拟动作回复。

Optimized NLU flow / 优化后的 NLU 流程：

用户发送 POST 请求 -> /chatnlu-server/v1
├─ Extract parameters: query 指令, trace_id, enable_action_router
├─ Normalize and recall candidate intents
│  ├─ Local keyword recall: fast, deterministic, good for common Chinese drone commands
│  └─ Optional remote recall: enabled by INTENT_URL and ENABLE_REMOTE_INTENT_RECALL
├─ Build a small function-call tool list from recalled candidates
│  └─ This avoids sending every tool to the LLM and makes the decision easier to debug
├─ Call the configured LLM only when config.ini provides api_key/base_url/model_id
│  ├─ If LLM succeeds: parse function_call name and arguments
│  └─ If LLM fails or is not configured: fall back to the best recalled intent and rule slots
├─ Convert the legacy "意图-槽位" text into structured JSON fields
├─ Map Chinese intent -> intent_id -> function name
├─ If enable_action_router is true, run ActionRouter backed by LangGraph
│  ├─ Normal query/draft actions: return simulated tool response
│  ├─ Forbidden actions: return blocked
│  └─ Safety-critical actions: interrupt graph execution and return approval_id/thread_id
└─ Return normalized JSON for callers, dashboard, audit, or future workflow engines

Human-in-the-loop implementation / 人在回路实现：
- LangGraph StateGraph routes action state through classify_action -> human_approval -> finalize.
- Safety-critical functions call interrupt(...), which pauses the graph and persists a checkpoint by thread_id.
- The API returns approval_required, approval_id, and thread_id to the caller.
- A human approves/rejects through UI or API, then /chatnlu-server/resume calls Command(resume={...}).
- Even after approval, this MVP does not directly control a real drone; it only returns approved intent metadata.

Interview answer / 面试表达：
Human-in-the-loop is implemented as a graph interrupt plus persisted checkpoint. The workflow pauses before a safety-critical action,
returns an approval task to the operator, and resumes the same graph thread only after a human decision is submitted.
"""

from __future__ import annotations

import logging
import os
import time
from typing import Any, Literal

import uvicorn
from fastapi import FastAPI, Request
from pydantic import BaseModel

from app.action_router import ActionRouter
from app.llm_tools.tool_registry import function_tool_schemas, list_nlu_intents, list_unified_tools
from app.intent import predict_intent
from app.intent.legacy_nlu_adapter import format_nlu

app = FastAPI(title="SkyOps NLU Inference API", version="0.1.0")
logger = logging.getLogger("skyops.infer")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s - %(message)s")

INTENT_URL = os.getenv("INTENT_URL", "")
ENABLE_REMOTE_RECALL = os.getenv("ENABLE_REMOTE_INTENT_RECALL", "false").lower() == "true"


class ResumeActionRequest(BaseModel):
    """Request body for resuming a LangGraph human-in-the-loop interrupt."""

    thread_id: str
    decision: Literal["approved", "rejected"]


@app.get("/chatnlu-server/tools")
def list_function_tools() -> dict[str, Any]:
    """Expose current NLU intent schemas for debugging and UI inspection."""

    tools = function_tool_schemas()
    return {"count": len(tools), "tools": tools, "nlu_intents": list_nlu_intents(), "unified_tools": list_unified_tools()}


@app.post("/chatnlu-server/v1")
async def inference(request: Request) -> dict[str, Any]:
    """Infer Chinese drone intent and optionally run the LangGraph ActionRouter."""

    json_info = await request.json()
    begin = time.time()

    # `enable_action_router` is the new explicit name. `enable_dm` remains as a
    # compatibility alias for callers following the older reference implementation.
    query = json_info.get("query", "")
    enable_action_router = json_info.get("enable_action_router", json_info.get("enable_dm", True))
    trace_id = json_info.get("trace_id", "1")

    prediction = predict_intent(query, trace_id, INTENT_URL, ENABLE_REMOTE_RECALL)
    nlu = format_nlu(prediction.display_name, prediction.slots)
    intent = prediction.display_name
    slots = prediction.slots
    intent_id = prediction.intent_id
    func_name = prediction.function

    response: dict[str, Any] = {
        "query": query,
        "trace_id": trace_id,
        "status": prediction.status,
        "intent": intent,
        "intent_id": intent_id,
        "function": func_name,
        "slots": slots,
        "nlu": nlu,
        "clarification": prediction.clarification.model_dump() if prediction.clarification else None,
        "debug": prediction.model_dump(),
    }

    # ActionRouter is backed by LangGraph. Safety-critical actions return an
    # interrupt payload containing approval_id and thread_id instead of executing.
    # 中文说明：安全关键动作只生成审批中断，不做真机控制。
    if enable_action_router and prediction.status != "clarification_required":
        action_handler = ActionRouter.get("drone")
        if action_handler:
            action_result = await action_handler(func_name, query, slots)
            if action_result:
                tool_response, nlg = action_result
                response["tool"] = tool_response
                response["nlg"] = nlg

    response["cost"] = time.time() - begin
    logger.info("NLU response: %s", response)
    return response


@app.post("/chatnlu-server/resume")
def resume_action(request: ResumeActionRequest) -> dict[str, Any]:
    """Resume a paused LangGraph workflow after human approval or rejection."""

    tool_response, nlg = ActionRouter.resume_drone(request.thread_id, request.decision)
    return {"thread_id": request.thread_id, "decision": request.decision, "tool": tool_response, "nlg": nlg}


if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8009, workers=1)
