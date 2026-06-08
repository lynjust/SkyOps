from app.orchestration.agent_protocol import AgentTaskEnvelope, get_agent_card
from app.orchestration.subagent_runner import SubAgentRunner
from app.prompts.sub_agents import get_sub_agent_prompt


def test_subagent_runner_disabled_without_configured_llm(tmp_path, monkeypatch) -> None:
    config = tmp_path / "config.ini"
    config.write_text(
        """
[llm]
base_url =
api_key =
model_id = test-model

[agentic]
llm_subagents_enabled = true
""".strip(),
        encoding="utf-8",
    )
    monkeypatch.setenv("SKYOPS_CONFIG", str(config))

    assert SubAgentRunner().enabled() is False


def test_subagent_prompt_is_agent_specific() -> None:
    mission = get_sub_agent_prompt("mission_planning")
    command = get_sub_agent_prompt("direct_drone_command")

    assert "Mission Planning Subagent" in mission.system_prompt
    assert "ActionRouter" in command.system_prompt


def test_subagent_nlu_hint_uses_agent_manifest() -> None:
    runner = SubAgentRunner()
    envelope = AgentTaskEnvelope(
        task_id="direct_drone_command",
        agent="direct_drone_command",
        instruction="马上返航",
        context={},
        card=get_agent_card("direct_drone_command"),
    )
    hint = runner._classify_if_useful(envelope, envelope.card.tool_manifest)  # type: ignore[union-attr]

    assert hint["used"] is True
    assert hint["function"] == "Drone_Return_Home"
