"""
SkyOps detailed comment: Defines the central orchestrator for the MVP.

English learning note:
- AgentOrchestrator receives the user request and asks AgentRouter which specialist should handle it.
- Specialist agents perform planning, monitoring, analysis, reporting, or dispatch work.
- Direct drone commands are delegated to ActionRouter so LangGraph human-in-the-loop and safety approval cannot be bypassed.

中文说明：这里是主编排 Agent。它先路由到专业 Agent，只有动作边界才进入 ActionRouter。
"""

from __future__ import annotations

import time
from collections.abc import AsyncIterator
from typing import Any

from app.action_router import ActionRouter
from app.agents.agent_router import AgentRouteDecision, agent_router
from app.agents.data_analysis_agent import DataAnalysisAgent
from app.agents.fleet_dispatch_agent import FleetDispatchAgent
from app.agents.flight_monitor_copilot import FlightMonitorCopilot
from app.agents.incident_response_agent import IncidentResponseAgent
from app.agents.intent_gate import intent_gate
from app.agents.llm_rewrite import rewrite_with_llm
from app.agents.llm_nlg import generate_final_response, stream_final_response
from app.agents.mission_planning_agent import MissionPlanningAgent
from app.agents.preflight_check_agent import PreflightCheckAgent
from app.agents.report_agent import ReportAgent
from app.conversation import conversation_memory_service
from app.domain.models import AgentChatRequest, AgentChatResponse, ToolCallResult
from app.evaluators import run_final_result_hooks, run_post_agent_hooks
from app.intent import predict_intent
from app.intent.legacy_nlu_adapter import format_nlu
from app.llm_tools.agent_tool_manifest import get_agent_tool_manifest
from app.llm_tools.skills import select_skill
from app.llm_tools.skills.toolchain_playbooks import get_toolchain_playbook
from app.llm_tools.tool_filter import select_tools_for_agent
from app.mcp.gateway import mcp_gateway
from app.orchestration.coordinator import ArbitrationRecord, OrchestrationCoordinator, OrchestrationPlan, RouteRecord
from app.orchestration.agent_protocol import AgentTaskEnvelope, AgentTaskResult, get_agent_card
from app.orchestration.progress_events import arbitration_event, nlg_event, progress_event, route_event, task_graph_event
from app.orchestration.prompt_chain import build_prompt_chain_trace
from app.orchestration.subagent_runner import SubAgentRunner
from app.orchestration.task_graph import TaskNode, plan_task_graph
from app.orchestration.task_runner import TaskRunner


class AgentOrchestrator:
    """Coordinates specialist agents without allowing autonomous flight control.

    English interview note:
    - This is the main-agent layer: memory -> rewrite -> arbitration/routing ->
      TaskGraph -> specialist agents -> validation -> final NLG.
    - Direct drone commands are delegated to ``ActionRouter``. That keeps
      LangGraph approval interrupts and audit logging outside the normal
      specialist-agent path.

    中文说明：
    - 这是主 Agent 编排层：记忆、改写、仲裁/路由、任务图、专业 Agent、校验、最终回复。
    - 直接无人机动作交给 ActionRouter，确保安全审批和审计不会被专业 Agent 绕过。
    """

    def __init__(self) -> None:
        self.agent_router = agent_router
        self.mission_planning = MissionPlanningAgent()
        self.preflight = PreflightCheckAgent()
        self.monitor = FlightMonitorCopilot()
        self.incident = IncidentResponseAgent()
        self.analysis = DataAnalysisAgent()
        self.report = ReportAgent()
        self.dispatch = FleetDispatchAgent()
        self.coordinator = OrchestrationCoordinator(self.agent_router)
        self.task_runner = TaskRunner()
        self.subagent_runner = SubAgentRunner()

    async def handle_chat(self, request: AgentChatRequest) -> AgentChatResponse:
        """Route an operator request while maintaining hierarchical conversation memory."""

        prepared = await self._prepare_chat(request)
        timing_ms = prepared["timing_ms"]
        route_decision = prepared["route_decision"]
        orchestration_plan = prepared["orchestration_plan"]
        result = prepared["result"]
        conversation_id = prepared["conversation_id"]
        total_start = prepared["total_start"]
        rewritten_message = str(prepared["context"].get("rewritten_message", request.message))
        rewrite_debug = prepared["context"].get("rewrite_debug") if isinstance(prepared["context"].get("rewrite_debug"), dict) else None

        fallback_message = self._fallback_message(route_decision, result)
        result["_result_validation"] = run_final_result_hooks(result)
        stage_start = time.perf_counter()
        response_message, nlg_debug = generate_final_response(
            request.message,
            {"orchestration": orchestration_plan.model_dump(), "route": route_decision.model_dump(), "agent_result": result},
            fallback_message,
        )
        timing_ms["final_nlg"] = self._elapsed_ms(stage_start)

        latest_memory, route_debug = self._finish_chat_turn(
            conversation_id=conversation_id,
            request=request,
            route_decision=route_decision,
            result=result,
            response_message=response_message,
            nlg_debug=nlg_debug,
            timing_ms=timing_ms,
            total_start=total_start,
        )

        prompt_chain = build_prompt_chain_trace(
            original_message=request.message,
            rewritten_message=rewritten_message,
            orchestration_plan=orchestration_plan,
            route_decision=route_decision,
            result=result,
            final_nlg_debug=nlg_debug,
            rewrite_debug=rewrite_debug,
        )

        return AgentChatResponse(
            conversation_id=conversation_id,
            message=response_message,
            structured_result={
                "route": route_decision.model_dump(),
                "orchestration": orchestration_plan.model_dump(),
                "prompt_chain": prompt_chain,
                "agent_result": result,
                "memory": latest_memory.compact_context(),
                "debug": route_debug,
                "route_debug": route_debug,
                **result,
            },
        )

    async def stream_chat(self, request: AgentChatRequest) -> AsyncIterator[dict[str, Any]]:
        """Yield structured progress events and streamed final NLG chunks."""

        total_start = time.perf_counter()
        stage_start = total_start
        timing_ms: dict[str, float] = {}

        conversation_id = conversation_memory_service.resolve_conversation_id(request.user_id, request.conversation_id or request.context.get("conversation_id"))
        memory_context = conversation_memory_service.compact_context(conversation_id, request.user_id, message=request.message)
        timing_ms["memory_load"] = self._elapsed_ms(stage_start)
        yield progress_event("memory", "complete", "Conversation memory loaded.", {"conversation_id": conversation_id})

        stage_start = time.perf_counter()
        conversation_memory_service.append_turn(conversation_id, request.user_id, "user", request.message, {"source": "agent_chat"})
        timing_ms["append_user_turn"] = self._elapsed_ms(stage_start)
        yield progress_event("memory", "complete", "User turn saved.", {"conversation_id": conversation_id})

        context = {
            **request.context,
            "original_message": request.message,
            "message": request.message,
            "user_id": request.user_id,
            "conversation_id": conversation_id,
            "memory": memory_context,
        }
        stage_start = time.perf_counter()
        gate_result = intent_gate.evaluate(request.message)
        context["intent_gate"] = gate_result.model_dump()
        timing_ms["intent_gate"] = self._elapsed_ms(stage_start)
        yield progress_event("intent_gate", "complete", "Intent gate evaluated current query.", context["intent_gate"])
        if gate_result.should_short_circuit:
            route_decision = AgentRouteDecision(
                route="general_chat",
                confidence=gate_result.confidence,
                reason="High-confidence noise_reject stopped before rewrite/router.",
                source="rules",
                rule_scores={"general_chat": 5},
                arbitration_label="CHAT",
                arbitration_source="rules",
                arbitration_reason="Intent gate short-circuited before rewrite/router.",
            )
            orchestration_plan = OrchestrationPlan(
                arbitration=ArbitrationRecord(label="CHAT", source="rules", reason=route_decision.arbitration_reason, cost=None),
                route=RouteRecord(route="general_chat", confidence=route_decision.confidence, source="rules", reason=route_decision.reason),
                route_decision=route_decision,
                task_graph=plan_task_graph(route_decision),
                planner_debug={"skipped": True, "reason": "intent_gate_short_circuit"},
            )
            result = self._run_general_chat(route_decision, context)
            result["_intent_gate"] = context["intent_gate"]
            fallback_message = self._fallback_message(route_decision, result)
            latest_memory, route_debug = self._finish_chat_turn(
                conversation_id=conversation_id,
                request=request,
                route_decision=route_decision,
                result=result,
                response_message=fallback_message,
                nlg_debug={"used": False, "reason": "intent_gate_short_circuit"},
                timing_ms=timing_ms,
                total_start=total_start,
            )
            prompt_chain = build_prompt_chain_trace(
                original_message=request.message,
                rewritten_message=request.message,
                orchestration_plan=orchestration_plan,
                route_decision=route_decision,
                result=result,
                final_nlg_debug={"used": False, "reason": "intent_gate_short_circuit"},
                rewrite_debug={"used": False, "reason": "intent_gate_short_circuit"},
            )
            yield {
                "type": "done",
                "conversation_id": conversation_id,
                "message": fallback_message,
                "structured_result": {
                    "route": route_decision.model_dump(),
                    "orchestration": orchestration_plan.model_dump(),
                    "prompt_chain": prompt_chain,
                    "agent_result": result,
                    "memory": latest_memory.compact_context(),
                    "debug": route_debug,
                    "route_debug": route_debug,
                    **result,
                },
            }
            return

        context = self._prepare_main_agent_context(context)
        rewritten_message = str(context.get("rewritten_message", request.message))
        rewrite_debug = context.get("rewrite_debug") if isinstance(context.get("rewrite_debug"), dict) else None
        prompt_chain = build_prompt_chain_trace(
            original_message=request.message,
            rewritten_message=rewritten_message,
            final_nlg_debug=None,
            rewrite_debug=rewrite_debug,
        )
        yield progress_event("prompt_chain", "running", "Prompt chain started.", prompt_chain)

        yield progress_event("arbitration", "running", "Running arbitration coordinator.")
        stage_start = time.perf_counter()
        orchestration_plan = self.coordinator.plan(rewritten_message, context)
        route_decision = orchestration_plan.route_decision
        timing_ms["agent_route"] = self._elapsed_ms(stage_start)
        context = self._attach_skill_context(context, route_decision.route)
        prompt_chain = build_prompt_chain_trace(
            original_message=request.message,
            rewritten_message=rewritten_message,
            orchestration_plan=orchestration_plan,
            route_decision=route_decision,
            final_nlg_debug=None,
            rewrite_debug=rewrite_debug,
        )
        yield arbitration_event(orchestration_plan.arbitration.model_dump())
        yield route_event(orchestration_plan.route.model_dump())
        yield task_graph_event(orchestration_plan.task_graph.model_dump())
        yield progress_event("prompt_chain", "running", "Prompt chain planned.", prompt_chain)

        stage_start = time.perf_counter()
        result: dict[str, Any] = {}
        async for update in self.task_runner.stream(
            orchestration_plan.task_graph,
            lambda node, aggregate: self._run_task_node(node, route_decision, context, aggregate),
        ):
            if update.final_result is not None:
                result = update.final_result
            else:
                yield update.event
        result["_intent_gate"] = context.get("intent_gate", {})
        timing_ms["routed_agent"] = self._elapsed_ms(stage_start)

        fallback_message = self._fallback_message(route_decision, result)
        tool_payload = {"orchestration": orchestration_plan.model_dump(), "route": route_decision.model_dump(), "agent_result": result}
        prompt_chain = build_prompt_chain_trace(
            original_message=request.message,
            rewritten_message=rewritten_message,
            orchestration_plan=orchestration_plan,
            route_decision=route_decision,
            result=result,
            final_nlg_debug=None,
            rewrite_debug=rewrite_debug,
        )

        yield {
            "type": "meta",
            "conversation_id": conversation_id,
            "route": route_decision.model_dump(),
            "orchestration": orchestration_plan.model_dump(),
            "prompt_chain": prompt_chain,
            "result": result,
        }

        yield nlg_event("running", {"stream": True})
        stage_start = time.perf_counter()
        response_message = ""
        nlg_debug: dict[str, Any] = {"used": False, "reason": "stream_not_completed", "stream": True}
        for event in stream_final_response(request.message, tool_payload, fallback_message):
            event_type = event.get("type")
            if event_type == "token":
                response_message += str(event.get("content", ""))
                yield event
            elif event_type == "done":
                response_message = str(event.get("message") or response_message or fallback_message)
                nlg_debug = event.get("debug") if isinstance(event.get("debug"), dict) else nlg_debug
        timing_ms["final_nlg"] = self._elapsed_ms(stage_start)
        yield nlg_event("complete", nlg_debug)

        latest_memory, route_debug = self._finish_chat_turn(
            conversation_id=conversation_id,
            request=request,
            route_decision=route_decision,
            result=result,
            response_message=response_message or fallback_message,
            nlg_debug=nlg_debug,
            timing_ms=timing_ms,
            total_start=total_start,
        )
        prompt_chain = build_prompt_chain_trace(
            original_message=request.message,
            rewritten_message=rewritten_message,
            orchestration_plan=orchestration_plan,
            route_decision=route_decision,
            result=result,
            final_nlg_debug=nlg_debug,
            rewrite_debug=rewrite_debug,
        )
        yield {
            "type": "done",
            "conversation_id": conversation_id,
            "message": response_message or fallback_message,
            "structured_result": {
                "route": route_decision.model_dump(),
                "orchestration": orchestration_plan.model_dump(),
                "prompt_chain": prompt_chain,
                "agent_result": result,
                "memory": latest_memory.compact_context(),
                "debug": route_debug,
                "route_debug": route_debug,
                **result,
            },
        }
    async def _prepare_chat(self, request: AgentChatRequest) -> dict[str, Any]:
        total_start = time.perf_counter()
        stage_start = total_start
        timing_ms: dict[str, float] = {}

        conversation_id = conversation_memory_service.resolve_conversation_id(request.user_id, request.conversation_id or request.context.get("conversation_id"))
        memory_context = conversation_memory_service.compact_context(conversation_id, request.user_id, message=request.message)
        timing_ms["memory_load"] = self._elapsed_ms(stage_start)

        stage_start = time.perf_counter()
        conversation_memory_service.append_turn(conversation_id, request.user_id, "user", request.message, {"source": "agent_chat"})
        timing_ms["append_user_turn"] = self._elapsed_ms(stage_start)

        context = {
            **request.context,
            "original_message": request.message,
            "message": request.message,
            "user_id": request.user_id,
            "conversation_id": conversation_id,
            "memory": memory_context,
        }
        stage_start = time.perf_counter()
        gate_result = intent_gate.evaluate(request.message)
        context["intent_gate"] = gate_result.model_dump()
        timing_ms["intent_gate"] = self._elapsed_ms(stage_start)
        if gate_result.should_short_circuit:
            return self._build_intent_gate_short_circuit(
                request=request,
                conversation_id=conversation_id,
                context=context,
                timing_ms=timing_ms,
                total_start=total_start,
                reason="High-confidence noise_reject stopped before rewrite/router.",
            )

        context = self._prepare_main_agent_context(context)
        rewrite_debug = context.get("rewrite_debug") if isinstance(context.get("rewrite_debug"), dict) else None
        rewritten_message = str(context.get("rewritten_message", request.message))
        stage_start = time.perf_counter()
        orchestration_plan = self.coordinator.plan(rewritten_message, context)
        route_decision = orchestration_plan.route_decision
        timing_ms["agent_route"] = self._elapsed_ms(stage_start)
        context = self._attach_skill_context(context, route_decision.route)

        stage_start = time.perf_counter()
        result = await self.task_runner.run(
            orchestration_plan.task_graph,
            lambda node, aggregate: self._run_task_node(node, route_decision, context, aggregate),
        )
        result["_intent_gate"] = context.get("intent_gate", {})
        timing_ms["routed_agent"] = self._elapsed_ms(stage_start)
        return {
            "conversation_id": conversation_id,
            "route_decision": route_decision,
            "orchestration_plan": orchestration_plan,
            "result": result,
            "context": context,
            "rewrite_debug": rewrite_debug,
            "timing_ms": timing_ms,
            "total_start": total_start,
        }

    def _build_intent_gate_short_circuit(
        self,
        *,
        request: AgentChatRequest,
        conversation_id: str,
        context: dict[str, Any],
        timing_ms: dict[str, float],
        total_start: float,
        reason: str,
    ) -> dict[str, Any]:
        """Return a standard prepared payload for high-confidence gate rejects."""

        route_decision = AgentRouteDecision(
            route="general_chat",
            confidence=float(context.get("intent_gate", {}).get("confidence", 0.95)) if isinstance(context.get("intent_gate"), dict) else 0.95,
            reason=reason,
            source="rules",
            rule_scores={"general_chat": 5},
            arbitration_label="CHAT",
            arbitration_source="rules",
            arbitration_reason="Intent gate short-circuited before rewrite/router.",
        )
        orchestration_plan = OrchestrationPlan(
            arbitration=ArbitrationRecord(label="CHAT", source="rules", reason=route_decision.arbitration_reason, cost=None),
            route=RouteRecord(route="general_chat", confidence=route_decision.confidence, source="rules", reason=route_decision.reason),
            route_decision=route_decision,
            task_graph=plan_task_graph(route_decision),
            planner_debug={"skipped": True, "reason": "intent_gate_short_circuit"},
        )
        result = self._run_general_chat(route_decision, {**context, "message": request.message})
        result["_intent_gate"] = context.get("intent_gate", {})
        result["_task_trace"] = []
        timing_ms.setdefault("agent_route", 0.0)
        timing_ms.setdefault("routed_agent", 0.0)
        return {
            "conversation_id": conversation_id,
            "route_decision": route_decision,
            "orchestration_plan": orchestration_plan,
            "result": result,
            "context": {**context, "rewritten_message": request.message, "rewrite_debug": {"used": False, "reason": "intent_gate_short_circuit"}},
            "rewrite_debug": {"used": False, "reason": "intent_gate_short_circuit"},
            "timing_ms": timing_ms,
            "total_start": total_start,
        }

    def _finish_chat_turn(
        self,
        *,
        conversation_id: str,
        request: AgentChatRequest,
        route_decision: AgentRouteDecision,
        result: dict[str, Any],
        response_message: str,
        nlg_debug: dict[str, Any],
        timing_ms: dict[str, float],
        total_start: float,
    ):
        stage_start = time.perf_counter()
        conversation_memory_service.update_working_memory(
            conversation_id,
            request.user_id,
            active_route=route_decision.route,
            active_intent=result.get("function") or result.get("intent"),
            filled_slots=self._extract_memory_slots(result),
            pending_action=result.get("tool") if isinstance(result.get("tool"), dict) else None,
        )
        timing_ms["update_working_memory"] = self._elapsed_ms(stage_start)

        stage_start = time.perf_counter()
        latest_memory = conversation_memory_service.append_turn(
            conversation_id,
            request.user_id,
            "assistant",
            response_message,
            {"route": route_decision.model_dump(), "result_keys": list(result.keys())},
        )
        timing_ms["append_assistant_turn"] = self._elapsed_ms(stage_start)
        timing_ms["total"] = self._elapsed_ms(total_start)

        route_debug: dict[str, Any] = {
            "routed_agent": route_decision.route,
            "route_source": route_decision.source,
            "route_confidence": route_decision.confidence,
            "route_reason": route_decision.reason,
            "rule_scores": route_decision.rule_scores,
            "llm_route": route_decision.llm_route,
            "llm_reason": route_decision.llm_reason,
            "llm_cost_ms": round(route_decision.llm_cost * 1000, 2) if route_decision.llm_cost is not None else None,
            "llm_error": route_decision.llm_error,
            "arbitration_label": route_decision.arbitration_label,
            "arbitration_source": route_decision.arbitration_source,
            "arbitration_reason": route_decision.arbitration_reason,
            "arbitration_cost_ms": round(route_decision.arbitration_cost * 1000, 2) if route_decision.arbitration_cost is not None else None,
            "arbitration_error": route_decision.arbitration_error,
            "intent_gate": result.get("_intent_gate", {}) if isinstance(result.get("_intent_gate"), dict) else {},
            "timing_ms": timing_ms,
            "final_nlg": nlg_debug,
            "task_trace": result.get("_task_trace", []) if isinstance(result.get("_task_trace"), list) else [],
        }
        if isinstance(result.get("debug"), dict):
            route_debug["nlu_debug"] = result["debug"]
        return latest_memory, route_debug

    async def _run_task_node(
        self,
        node: TaskNode,
        route_decision: AgentRouteDecision,
        context: dict[str, Any],
        aggregate: dict[str, Any],
    ) -> dict[str, Any]:
        """Execute one route-specific TaskGraph node through the internal agent protocol."""

        card = get_agent_card(node.agent)
        node_context = self._build_agent_node_context(context, node, aggregate, card)
        node_context["active_agent"] = node.agent
        node_context["route"] = node.route or route_decision.route
        mission_plan = aggregate.get("mission_plan")
        if isinstance(mission_plan, dict):
            node_context.update(mission_plan)
        for artifact_name in node.input_artifacts:
            if artifact_name in aggregate:
                node_context[artifact_name] = aggregate[artifact_name]

        envelope_card = self._filtered_agent_card(card, node_context["tool_manifest"])
        envelope = AgentTaskEnvelope(
            task_id=node.id,
            agent=node.agent,
            instruction=str(context.get("message", "")),
            context=node_context,
            dependencies=node.depends_on,
            expected_artifacts=node.output_artifacts,
            card=envelope_card,
        )
        agent_result = await self._dispatch_agent_task(envelope, route_decision)
        return {**agent_result.artifacts, "_agent_results": [agent_result.model_dump()]}

    def _build_agent_node_context(self, context: dict[str, Any], node: TaskNode, aggregate: dict[str, Any], card: Any) -> dict[str, Any]:
        """Build the lean context passed to a specialist agent.

        English: Orchestration-only fields such as original_message,
        rewritten_message, and rewrite_debug stay in the main-agent trace. Child
        agents receive the rewritten ``message`` plus memory, skill hints, card,
        manifest, and declared input artifacts.
        中文：原始输入、改写调试等属于主编排层；子 Agent 只接收改写后的 message、记忆、skill、Agent Card、工具清单和上游 artifact。
        """

        excluded = {"original_message", "rewritten_message", "rewrite_debug"}
        allowed = {key: value for key, value in context.items() if key not in excluded}
        original_message = str(context.get("original_message") or "")
        rewritten_message = str(context.get("message") or "")
        node_agent = str(getattr(node, "agent", ""))
        if node_agent == "direct_drone_command" and original_message and original_message != rewritten_message:
            allowed["safety_raw_message"] = original_message
        full_card = card.model_dump()
        route = str(getattr(node, "route", "") or context.get("route", ""))
        playbook = get_toolchain_playbook(route)
        manifest_agent = node_agent or str(card.tool_manifest.get("agent", "") if isinstance(card.tool_manifest, dict) else "")
        filtered_manifest = select_tools_for_agent(
            message=str(context.get("message", "")),
            route=route,
            agent=manifest_agent,
            manifest=card.tool_manifest,
            skill=context.get("skill") if isinstance(context.get("skill"), dict) else None,
            playbook=playbook,
        )
        allowed["agent_card"] = {**full_card, "tool_manifest": filtered_manifest}
        allowed["tool_manifest"] = filtered_manifest
        allowed["context_policy"] = {
            "message": "rewritten_only",
            "long_term_memory": "hook_loaded",
            "tool_manifest": "manifest_rule_prefilter_query_tool_scorer_top_k",
            "input_artifacts": node.input_artifacts,
        }
        for artifact_name in node.input_artifacts:
            if artifact_name in aggregate:
                allowed[artifact_name] = aggregate[artifact_name]
        return allowed

    def _filtered_agent_card(self, card: Any, filtered_manifest: dict[str, Any]) -> Any:
        """Create an envelope card whose prompt-facing manifest is already filtered."""

        return type(
            "FilteredAgentCard",
            (),
            {
                "tool_manifest": filtered_manifest,
                "model_dump": lambda _self: {**card.model_dump(), "tool_manifest": filtered_manifest},
            },
        )()

    async def _dispatch_agent_task(self, envelope: AgentTaskEnvelope, route_decision: AgentRouteDecision) -> AgentTaskResult:
        """Send one task envelope to a specialist agent and normalize artifacts."""

        agent = envelope.agent
        context = envelope.context
        if self.subagent_runner.enabled() and context.get("use_llm_subagent", True) is not False:
            llm_result = await self.subagent_runner.run(envelope)
            if self._accept_llm_subagent_result(envelope, route_decision, llm_result):
                self._attach_validation_trace(agent, llm_result.artifacts)
                return llm_result

        if agent == "mission_planning":
            artifacts = {"mission_plan": await self.mission_planning.run(context)}
        elif agent == "preflight_check":
            artifacts = {"preflight_check": await self.preflight.run(context)}
        elif agent == "fleet_dispatch":
            artifacts = {"dispatch_plan": await self.dispatch.run(context)}
        elif agent == "flight_monitor":
            artifacts = {"monitoring": await self.monitor.run(context)}
        elif agent == "incident_response":
            enriched_context = {"event_type": self._infer_event_type(context.get("message", "")), **context}
            artifacts = {"incident_response": await self.incident.run(enriched_context)}
        elif agent == "data_analysis":
            artifacts = {"analysis": await self.analysis.run({"flight_id": context.get("flight_id", "flight_001"), **context})}
        elif agent == "report":
            artifacts = {"report": await self.report.run({"flight_id": context.get("flight_id", "flight_001"), **context})}
        elif agent == "direct_drone_command":
            artifacts = await self._run_direct_drone_command(context)
        else:
            artifacts = self._run_general_chat(route_decision, context)

        self._attach_validation_trace(agent, artifacts)
        approval_ids = self._collect_approval_ids(artifacts)
        blocked = self._contains_blocked_result(artifacts)
        return AgentTaskResult(
            task_id=envelope.task_id,
            agent=agent,
            status="blocked" if blocked else "completed",
            artifacts=artifacts,
            tool_calls=self._summarize_tool_calls(agent, artifacts),
            approval_ids=approval_ids,
            blocked=blocked,
            message=artifacts.get("nlg") if isinstance(artifacts.get("nlg"), str) else None,
        )

    def _accept_llm_subagent_result(
        self,
        envelope: AgentTaskEnvelope,
        route_decision: AgentRouteDecision,
        llm_result: AgentTaskResult,
    ) -> bool:
        """Return true only when an LLM subagent satisfies the node contract.

        English: LLM subagents are useful for reasoning and drafting, but for
        operational tool-chain routes they must preserve the declared artifact
        keys and real MCP tool traces. Otherwise the orchestrator falls back to
        deterministic agents that call the mock MCP gateway directly.
        中文：LLM 子 Agent 可以辅助推理和草拟，但业务工具链必须保留稳定
        artifact key 和真实 MCP 调用 trace；不满足时自动回退到确定性 Agent。
        """

        meaningful_artifacts = [key for key in llm_result.artifacts if not key.startswith("_")]
        if not meaningful_artifacts:
            return False
        expected = [artifact for artifact in envelope.expected_artifacts if artifact]
        if expected and not all(artifact in llm_result.artifacts for artifact in expected):
            return False
        playbook = get_toolchain_playbook(route_decision.route)
        required_tools = playbook.required_tools_for_agent(envelope.agent) if playbook else ()
        if required_tools and not self._artifacts_contain_tools(llm_result.artifacts, required_tools):
            return False
        return True

    def _artifacts_contain_tools(self, artifacts: dict[str, Any], required_tools: tuple[str, ...]) -> bool:
        """Check whether nested artifact traces mention all required MCP tools."""

        text = str(self._collect_nested_tool_traces(artifacts))
        return all(tool in text for tool in required_tools)

    def _collect_nested_tool_traces(self, value: Any) -> list[dict[str, Any]]:
        """Collect nested MCP trace dictionaries from an artifact payload."""

        traces: list[dict[str, Any]] = []
        if isinstance(value, dict):
            trace = value.get("_tool_trace")
            if isinstance(trace, dict):
                traces.append(trace)
            elif isinstance(trace, list):
                traces.extend(item for item in trace if isinstance(item, dict))
            for item in value.values():
                traces.extend(self._collect_nested_tool_traces(item))
        elif isinstance(value, list):
            for item in value:
                traces.extend(self._collect_nested_tool_traces(item))
        return traces
    def _attach_validation_trace(self, route: str, artifacts: dict[str, Any]) -> None:
        checks = run_post_agent_hooks(route, artifacts)
        if checks:
            artifacts["_validation_trace"] = checks

    def _run_general_chat(self, route_decision: AgentRouteDecision, context: dict[str, Any]) -> dict[str, Any]:
        """Return a non-tool result for help, general chat, and unsupported input."""

        message = str(context.get("message", ""))
        label = route_decision.arbitration_label or "CHAT"
        gate = context.get("intent_gate") if isinstance(context.get("intent_gate"), dict) else {}
        if gate.get("response_type") == "clarify" or gate.get("safety_hint") == "clarify":
            answer = "这条输入暂时无法形成有效请求。请补充要查询的无人机、任务、航线、遥测或报告信息。"
        elif len(message.strip()) < 2:
            answer = "这条输入暂时无法形成有效请求。请补充要查询的无人机、任务、航线、遥测或报告信息。"
        elif any(word in message for word in ["怎么", "如何", "说明", "教程", "为什么", "功能", "风险", "不能"]):
            answer = (
                "无人机操作通常先创建任务或选择航线，再做飞前检查，确认电量、GPS/RTK、载荷、天气和空域；"
                "涉及起飞、降落、返航、急停等安全关键动作时，只能生成建议或审批请求，不能由 AI 直接执行。"
            )
        else:
            answer = "我主要负责 SkyOps 无人机运营相关问题，包括任务规划、飞前检查、飞行监控、异常处置、数据分析、报告生成和机队调度。"
        return {
            "answer": answer,
            "question": message,
            "arbitration_label": label,
            "tool_scope": "none",
            "tool_execution": "skipped_non_operational_arbitration" if label != "OPERATE" else "skipped_general_chat",
        }

    async def _run_direct_drone_command(self, context: dict[str, Any]) -> dict[str, Any]:
        """Convert direct drone text into an ActionRouter call guarded by LangGraph."""

        message = context.get("message", "")
        safety_query = f"{context.get('safety_raw_message', '')}\n{message}" if context.get("safety_raw_message") else str(message)
        tool_manifest = context.get("tool_manifest") if isinstance(context.get("tool_manifest"), dict) else get_agent_tool_manifest("direct_drone_command")
        allowed_function_tools = tool_manifest.get("nlu_intent_tools") if isinstance(tool_manifest.get("nlu_intent_tools"), list) else None
        if allowed_function_tools is None:
            allowed_function_tools = tool_manifest.get("function_tools") if isinstance(tool_manifest.get("function_tools"), list) else None
        prediction = predict_intent(message, trace_id=str(context.get("trace_id", "agent_chat")), allowed_function_tools=allowed_function_tools)
        nlu = format_nlu(prediction.display_name, prediction.slots)
        intent = prediction.display_name
        slots = prediction.slots
        intent_id = prediction.intent_id
        func_name = prediction.function
        if prediction.status == "clarification_required":
            return {
                "nlu": nlu,
                "intent": intent,
                "intent_id": intent_id,
                "function": func_name,
                "slots": slots,
                "debug": prediction.model_dump(),
                "tool": {
                    "status": "clarification_required",
                    "approval_required": False,
                    "executed": False,
                    "message": prediction.clarification.question if prediction.clarification else "请补充更明确的无人机操作意图。",
                },
                "nlg": prediction.clarification.question if prediction.clarification else "请补充更明确的无人机操作意图。",
            }
        action_handler = ActionRouter.get("drone")
        if not action_handler:
            return {"nlu": nlu, "intent": intent, "intent_id": intent_id, "function": func_name, "debug": prediction.model_dump(), "tool": None}
        tool_response, nlg = await action_handler(func_name, safety_query, slots)
        return {
            "nlu": nlu,
            "intent": intent,
            "intent_id": intent_id,
            "function": func_name,
            "slots": slots,
            "debug": prediction.model_dump(),
            "tool_manifest": tool_manifest,
            "tool": tool_response,
            "nlg": nlg,
        }

    def _prepare_main_agent_context(self, context: dict[str, Any]) -> dict[str, Any]:
        """Apply the main-agent input rewrite stage.

        Skill selection is intentionally not a hard pre-routing stage. The main
        agent first rewrites and arbitrates the request, then attaches skill
        context only for operational routes that benefit from domain hints.
        """

        original_message = str(context.get("original_message") or context.get("message", ""))
        memory = context.get("memory") if isinstance(context.get("memory"), dict) else {}
        rewritten_message, rewrite_debug = self._rewrite_user_input(original_message, memory)
        return {**context, "message": rewritten_message, "rewritten_message": rewritten_message, "rewrite_debug": rewrite_debug}

    def _attach_skill_context(self, context: dict[str, Any], route: str) -> dict[str, Any]:
        """Attach optional skill hints after routing, without making skill a prerequisite."""

        if route == "general_chat":
            return {**context, "skill": None, "skill_selection": "skipped_general_chat"}
        enriched = {**context}
        rewritten_message = str(enriched.get("message", ""))
        skill_id = select_skill(rewritten_message, enriched)
        playbook = get_toolchain_playbook(route)
        skill_manifest = {
            "skill_id": skill_id,
            "route_playbook": playbook.model_dump() if playbook else None,
        }
        if "site_id" not in enriched and skill_id == "solar_inspection_skill":
            enriched["site_id"] = "solar_site_A"
        enriched["skill"] = skill_manifest
        enriched["skill_selection"] = "post_route_hint"
        return enriched

    def _rewrite_user_input(self, message: str, memory: dict[str, Any]) -> tuple[str, dict[str, Any]]:
        """Deterministically rewrite light references before routing.

        The prompt for an LLM rewrite lives in ``REWRITE_SYSTEM_PROMPT``. This
        MVP keeps the runtime deterministic unless a dedicated rewrite LLM is
        added, but still records which prompt governs the stage.
        """

        llm_rewritten, llm_debug = rewrite_with_llm(message, memory)
        if llm_rewritten:
            return llm_rewritten, llm_debug

        rewritten = message.strip()
        working_memory = memory.get("working_memory") if isinstance(memory.get("working_memory"), dict) else {}
        filled_slots = working_memory.get("filled_slots") if isinstance(working_memory.get("filled_slots"), dict) else {}
        if rewritten and filled_slots:
            for pronoun in ["这个任务", "该任务", "刚才那个任务"]:
                if pronoun in rewritten and filled_slots.get("task_id"):
                    rewritten = rewritten.replace(pronoun, str(filled_slots["task_id"]))
            for pronoun in ["这个报告", "该报告"]:
                if pronoun in rewritten and filled_slots.get("report_id"):
                    rewritten = rewritten.replace(pronoun, str(filled_slots["report_id"]))
        return rewritten or message, {"used": False, "reason": "deterministic_fallback", "llm_debug": llm_debug}

    def _extract_memory_slots(self, result: dict[str, Any]) -> dict[str, Any]:
        """Extract useful slots from routed results into working memory."""

        slots: dict[str, Any] = {}
        if isinstance(result.get("slots"), dict):
            slots.update(result["slots"])
        mission_plan = result.get("mission_plan")
        if isinstance(mission_plan, dict):
            for key in ["mission_plan_id", "task_id", "altitude_m", "risk_level"]:
                if key in mission_plan:
                    slots[key] = mission_plan[key]
        report = result.get("report")
        if isinstance(report, dict) and "report_id" in report:
            slots["report_id"] = report["report_id"]
        return slots

    def _collect_approval_ids(self, value: Any) -> list[str]:
        """Collect approval ids from nested agent artifacts."""

        found: list[str] = []
        if isinstance(value, dict):
            approval_id = value.get("approval_id")
            if isinstance(approval_id, str) and approval_id:
                found.append(approval_id)
            for item in value.values():
                found.extend(self._collect_approval_ids(item))
        elif isinstance(value, list):
            for item in value:
                found.extend(self._collect_approval_ids(item))
        return list(dict.fromkeys(found))

    def _contains_blocked_result(self, value: Any) -> bool:
        """Return true if any nested tool or agent artifact is blocked."""

        if isinstance(value, dict):
            if value.get("status") == "blocked" or value.get("blocked") is True:
                return True
            return any(self._contains_blocked_result(item) for item in value.values())
        if isinstance(value, list):
            return any(self._contains_blocked_result(item) for item in value)
        return False

    def _summarize_tool_calls(self, agent: str, artifacts: dict[str, Any]) -> list[dict[str, Any]]:
        """Expose a compact tool-call summary to the main agent without leaking internals."""

        summary: list[dict[str, Any]] = []
        tool = artifacts.get("tool")
        if isinstance(tool, dict):
            summary.append(
                {
                    "agent": agent,
                    "tool_name": tool.get("tool_name"),
                    "function": tool.get("function"),
                    "status": tool.get("status"),
                    "approval_id": tool.get("approval_id"),
                }
            )
        return summary

    @staticmethod
    def _elapsed_ms(start: float) -> float:
        """Return elapsed monotonic time in milliseconds for route-debug UI."""

        return round((time.perf_counter() - start) * 1000, 2)

    def _fallback_message(self, route_decision: AgentRouteDecision, result: dict[str, Any]) -> str:
        """Return a user-facing fallback if the configured LLM is unavailable."""

        answer = result.get("answer")
        if route_decision.route == "general_chat" and isinstance(answer, str) and answer.strip():
            return answer.strip()
        nlg = result.get("nlg")
        if isinstance(nlg, str) and nlg.strip():
            return nlg.strip()
        return self._message_for_route(route_decision)

    def _message_for_route(self, route_decision: AgentRouteDecision) -> str:
        """Build a concise Chinese response for the selected route."""

        messages = {
            "mission_planning": "已路由到任务规划 Agent，并生成航线草案、飞前检查和调度建议。",
            "preflight_check": "已路由到飞前检查 Agent，返回飞前安全检查结果。",
            "flight_monitor": "已路由到飞行监控 Copilot，返回遥测风险判断。",
            "incident_response": "已路由到异常处置 Agent，仅输出建议并创建必要审批。",
            "data_analysis": "已路由到数据分析 Agent，返回模拟缺陷识别结果。",
            "report": "已路由到报告 Agent，生成报告草稿。",
            "fleet_dispatch": "已路由到机队调度 Agent，生成调度计划。",
            "direct_drone_command": "已路由到 ActionRouter 安全边界；安全关键动作需要人工审批。",
            "general_chat": "已进入通用助手响应，未触发无人机动作。",
        }
        return messages[route_decision.route]

    def _infer_event_type(self, message: str) -> str:
        """Map Chinese incident wording into a supported incident type."""

        if "失联" in message or "链路" in message:
            return "lost_link"
        if "gps" in message.lower() or "定位" in message:
            return "weak_gps"
        if "rtk" in message.lower():
            return "rtk_lost"
        if "风" in message:
            return "high_wind"
        if "偏航" in message or "偏离" in message:
            return "route_deviation"
        return "low_battery"

    async def run_workflow(self, workflow_name: str, context: dict[str, Any]) -> dict[str, Any]:
        """Run deterministic MVP workflows for tests and scenario replay."""

        if workflow_name == "solar_inspection":
            chat = await self.handle_chat(AgentChatRequest(user_id=context.get("user_id", "operator_001"), message=context["message"], context=context))
            findings = await self.analysis.run({"flight_id": context.get("flight_id", "flight_001")})
            report = await self.report.run({"flight_id": context.get("flight_id", "flight_001")})
            return {**chat.structured_result, "findings": findings["findings"], "report": report}
        if workflow_name == "monitor_event":
            return await self.monitor.run(context)
        raise ValueError(f"Unknown workflow: {workflow_name}")

    async def call_tool(self, agent_name: str, tool_name: str, arguments: dict[str, Any]) -> ToolCallResult:
        """Expose MCP gateway calls for routes and tests while preserving policy checks."""

        return await mcp_gateway.call_tool(agent_name, tool_name, arguments)


orchestrator = AgentOrchestrator()
