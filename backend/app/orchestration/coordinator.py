"""Arbitration coordinator for structured SkyOps plans."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from app.agents.agent_router import AgentRouteDecision, AgentRouter, agent_router
from app.orchestration.llm_dag_planner import plan_task_graph_with_llm
from app.orchestration.task_graph import TaskGraph, plan_task_graph


@dataclass(frozen=True)
class ArbitrationRecord:
    label: str | None
    source: str | None
    reason: str | None
    cost: float | None

    def model_dump(self) -> dict[str, Any]:
        return {
            "label": self.label,
            "source": self.source,
            "reason": self.reason,
            "cost": self.cost,
        }


@dataclass(frozen=True)
class RouteRecord:
    route: str
    confidence: float
    source: str
    reason: str

    def model_dump(self) -> dict[str, Any]:
        return {
            "route": self.route,
            "confidence": self.confidence,
            "source": self.source,
            "reason": self.reason,
        }


@dataclass(frozen=True)
class OrchestrationPlan:
    arbitration: ArbitrationRecord
    route: RouteRecord
    route_decision: AgentRouteDecision
    task_graph: TaskGraph
    planner_debug: dict[str, Any] | None = None

    def model_dump(self) -> dict[str, Any]:
        return {
            "arbitration": self.arbitration.model_dump(),
            "route": self.route.model_dump(),
            "route_decision": self.route_decision.model_dump(),
            "task_graph": self.task_graph.model_dump(),
            "planner_debug": self.planner_debug or {},
        }


class OrchestrationCoordinator:
    """Builds a structured plan from memory, arbitration, route, and route-specific TaskGraph."""

    def __init__(self, router: AgentRouter | None = None) -> None:
        self.router = router or agent_router

    def plan(self, message: str, context: dict[str, Any]) -> OrchestrationPlan:
        route_decision = self.router.route(message, context)
        llm_graph, planner_debug = plan_task_graph_with_llm(message, context, route_decision)
        return OrchestrationPlan(
            arbitration=ArbitrationRecord(
                label=route_decision.arbitration_label,
                source=route_decision.arbitration_source,
                reason=route_decision.arbitration_reason,
                cost=route_decision.arbitration_cost,
            ),
            route=RouteRecord(
                route=route_decision.route,
                confidence=route_decision.confidence,
                source=route_decision.source,
                reason=route_decision.reason,
            ),
            route_decision=route_decision,
            task_graph=llm_graph or plan_task_graph(route_decision),
            planner_debug=planner_debug,
        )
