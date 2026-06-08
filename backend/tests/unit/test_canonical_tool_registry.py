from app.llm_tools.canonical_tool_registry import function_to_mcp_mapping, function_tool_schemas, list_canonical_tools, local_intent_rules


def test_canonical_registry_maps_function_tools_to_mcp_tools() -> None:
    mapping = function_to_mcp_mapping()

    assert mapping["Drone_Return_Home"] == "drone.execute_guarded_command"
    assert mapping["Mission_Set_Route"] == "mission.generate_coverage_route"
    assert mapping["Query_Flight_Status"] == "drone.get_vehicle_state"


def test_canonical_registry_exposes_agent_groups_and_execution_modes() -> None:
    tools = {tool["name"]: tool for tool in list_canonical_tools()}

    assert tools["drone.return_home"]["execution_mode"] == "approval_required"
    assert tools["drone.return_home"]["permission_level"] == "L4_SAFETY_CRITICAL"
    assert "command_agent" in tools["drone.return_home"]["agent_groups"]
    assert tools["drone.return_home"]["nlu_intents"][0]["function_name"] == "Drone_Return_Home"
    assert tools["mission.spec"]["mcp_tool"] == "mission.build_mission_spec"
    assert tools["mission.qgc_plan_export"]["adapter_boundary"] == "plan_first_mock"


def test_nlu_intent_tools_are_projected_from_canonical_registry() -> None:
    tool_names = {tool["function"]["name"] for tool in function_tool_schemas()}
    rules = local_intent_rules()

    assert "Drone_Return_Home" in tool_names
    assert "返航" in rules["Drone_Return_Home"]
