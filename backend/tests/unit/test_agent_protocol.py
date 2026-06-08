from app.orchestration.agent_protocol import get_agent_card, list_agent_cards
from app.orchestration.task_graph import plan_task_graph
from app.agents.agent_router import AgentRouteDecision


def test_agent_card_discloses_capability_not_private_state() -> None:
    card = get_agent_card("mission_planning").model_dump()

    assert card["name"] == "mission_agent"
    assert "input_schema" in card
    assert "output_schema" in card
    assert "tool_manifest" in card
    assert "Do not expose secrets" in card["disclosure_policy"]


def test_all_agent_cards_are_listed_for_main_agent_discovery() -> None:
    cards = list_agent_cards()

    assert set(cards) == {"mission_agent", "safety_agent", "inspection_agent", "report_agent", "command_agent", "general_agent"}
    assert cards["command_agent"]["max_permission_level"] == "L4_SAFETY_CRITICAL"


def test_global_dag_for_incident_response_contains_agent_tasks() -> None:
    graph = plan_task_graph(
        AgentRouteDecision(route="incident_response", confidence=0.9, reason="test", source="rules")
    )

    assert graph.mode == "simple_dag"
    assert [node.agent for node in graph.nodes] == ["flight_monitor", "incident_response"]
    assert graph.nodes[1].depends_on == ["flight_monitor"]
    assert graph.nodes[1].agent_card["name"] == "safety_agent"
