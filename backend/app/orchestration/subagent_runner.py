"""Optional LLM subagent runner used by the main agent as a Task tool."""

from __future__ import annotations

import json
import logging
import time
from typing import Any

from app.intent import predict_intent
from app.intent.legacy_nlu_adapter import format_nlu
from app.llm_client import chat_completion, parse_json_content
from app.orchestration.agent_protocol import AgentTaskEnvelope, AgentTaskResult
from app.prompts.sub_agents import get_sub_agent_prompt

logger = logging.getLogger("skyops.subagent_runner")


class SubAgentRunner:
    """Runs one specialist as an internal task tool with its own prompt/context."""

    def enabled(self) -> bool:
        from app.config import load_settings

        settings = load_settings()
        return bool(settings.agentic.llm_subagents_enabled and settings.llm.api_key and settings.llm.base_url)

    async def run(self, envelope: AgentTaskEnvelope) -> AgentTaskResult:
        """Call the configured LLM and normalize its JSON response."""

        started = time.time()
        card = envelope.card.model_dump() if envelope.card else {}
        manifest = card.get("tool_manifest") if isinstance(card.get("tool_manifest"), dict) else {}
        nlu_debug = self._classify_if_useful(envelope, manifest)
        payload = {
            "task_envelope": envelope.model_dump(),
            "agent_card": card,
            "tool_manifest": manifest,
            "nlu_hint": nlu_debug,
            "output_contract": {
                "artifacts": "object keyed by expected artifact names",
                "tool_calls": "list of requested or executed allowed tools",
                "approval_ids": "list",
                "blocked": "boolean",
                "message": "short summary",
            },
        }
        parsed, debug = self._call_llm(envelope.agent, payload)
        artifacts = parsed.get("artifacts") if isinstance(parsed.get("artifacts"), dict) else {}
        tool_calls = parsed.get("tool_calls") if isinstance(parsed.get("tool_calls"), list) else []
        approval_ids = [str(item) for item in parsed.get("approval_ids", [])] if isinstance(parsed.get("approval_ids"), list) else []
        blocked = bool(parsed.get("blocked", False))
        artifacts.setdefault("_subagent_trace", []).append(
            {
                "agent": envelope.agent,
                "prompt_ref": f"SUB_AGENT_PROMPTS.{envelope.agent}",
                "llm_used": debug.get("used", False),
                "cost_ms": debug.get("cost_ms"),
                "nlu_hint": nlu_debug,
                "tool_calls": tool_calls,
            }
        )
        return AgentTaskResult(
            task_id=envelope.task_id,
            agent=envelope.agent,
            status="blocked" if blocked else "completed",
            artifacts=artifacts,
            tool_calls=tool_calls,
            approval_ids=approval_ids,
            blocked=blocked,
            message=str(parsed.get("message") or ""),
        )

    def _classify_if_useful(self, envelope: AgentTaskEnvelope, manifest: dict[str, Any]) -> dict[str, Any]:
        tools = manifest.get("nlu_intent_tools") if isinstance(manifest.get("nlu_intent_tools"), list) else None
        if not tools:
            return {"used": False, "reason": "no_nlu_intent_tools"}
        prediction = predict_intent(envelope.instruction, trace_id=f"subagent-{envelope.task_id}", allowed_function_tools=tools)
        return {
            "used": True,
            "nlu": format_nlu(prediction.display_name, prediction.slots),
            "status": prediction.status,
            "intent": prediction.display_name,
            "intent_id": prediction.intent_id,
            "function": prediction.function,
            "slots": prediction.slots,
            "clarification": prediction.clarification.model_dump() if prediction.clarification else None,
            "debug": prediction.model_dump(),
        }

    def _call_llm(self, agent: str, payload: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
        spec = get_sub_agent_prompt(agent)
        messages = [
            {"role": "system", "content": spec.system_prompt},
            *[
                {"role": role, "content": content}
                for shot in spec.few_shots
                for role, content in (("user", shot["user"]), ("assistant", shot["assistant"]))
            ],
            {"role": "user", "content": json.dumps(payload, ensure_ascii=False, default=str)[:10000]},
        ]
        started = time.time()
        result = chat_completion(messages=messages, purpose=f"subagent:{agent}", timeout=30.0, temperature=0)
        if not result.used:
            logger.warning("SubAgentRunner LLM failed for %s: %s", agent, result.error)
            return {"artifacts": {}, "tool_calls": [], "approval_ids": [], "blocked": False, "message": "llm_subagent_failed"}, {"used": False, "reason": result.error, "cost_ms": result.cost_ms}
        parsed, parse_error = parse_json_content(result.payload)
        if parse_error or not parsed:
            logger.warning("SubAgentRunner LLM JSON parse failed for %s: %s", agent, parse_error)
            return {"artifacts": {}, "tool_calls": [], "approval_ids": [], "blocked": False, "message": "llm_subagent_failed"}, {
                "used": False,
                "reason": parse_error or "empty_json",
                "cost_ms": round((time.time() - started) * 1000, 2),
            }
        return parsed, {"used": True, "cost_ms": result.cost_ms}
