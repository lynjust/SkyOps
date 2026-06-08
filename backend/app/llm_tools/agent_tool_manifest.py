"""
Per-agent tool manifests for SkyOps.

The main agent uses this catalog to expose only the tools a specialist agent is
allowed to consider. NLU intent tools classify intent and slots; MCP tools
execute mock/backend capabilities through MCPGateway. Canonical mappings prevent
both layers from being treated as duplicate actions.
"""

from __future__ import annotations

from typing import Any

from app.llm_tools.tool_registry import canonical_tools_for_agent, function_to_mcp_mapping, function_tools_for_agent, mcp_tools_for_agent


AGENT_TOOL_GROUPS: dict[str, dict[str, Any]] = {
    "mission_agent": {"description": "Plan missions, routes, and dispatch drafts."},
    "safety_agent": {"description": "Check readiness, monitor telemetry, and handle incidents."},
    "inspection_agent": {"description": "Analyze inspection media and findings."},
    "report_agent": {"description": "Generate and export inspection reports."},
    "command_agent": {"description": "Parse direct commands and route risky actions to approval."},
    "general_agent": {
        "description": "Answer non-operational product or usage questions without tool execution.",
    },
}

AGENT_NAME_TO_ROUTE: dict[str, str] = {
    "mission_planning": "mission_agent",
    "fleet_dispatch": "mission_agent",
    "mission_planning_agent": "mission_agent",
    "fleet_dispatch_agent": "mission_agent",
    "preflight_check": "safety_agent",
    "flight_monitor": "safety_agent",
    "incident_response": "safety_agent",
    "preflight_check_agent": "safety_agent",
    "flight_monitor_copilot": "safety_agent",
    "incident_response_agent": "safety_agent",
    "data_analysis": "inspection_agent",
    "data_analysis_agent": "inspection_agent",
    "report": "report_agent",
    "command_agent": "command_agent",
    "direct_drone_command": "command_agent",
    "langgraph_action_router": "command_agent",
    "general_chat": "general_agent",
}


def get_agent_tool_manifest(agent_name: str) -> dict[str, Any]:
    """Return the unified function/MCP tool manifest for one specialist agent."""

    route = agent_route_for_name(agent_name) or "general_agent"
    group = AGENT_TOOL_GROUPS.get(route, AGENT_TOOL_GROUPS["general_agent"])
    canonical_tools = canonical_tools_for_agent(route)
    mcp_names = {tool.mcp_tool for tool in canonical_tools if tool.mcp_tool}
    mappings = function_to_mcp_mapping()
    return {
        "agent": route,
        "description": group["description"],
        "canonical_tools": [tool.model_dump() for tool in canonical_tools],
        "nlu_intent_tools": function_tools_for_agent(route),
        "function_tools": function_tools_for_agent(route),
        "mcp_tools": mcp_tools_for_agent(route),
        "canonical_mappings": {
            function_name: mcp_name for function_name, mcp_name in mappings.items() if mcp_name in mcp_names
        },
        "dedupe_rule": "NLU intent tools are classifiers only. Use the mapped MCP tool for backend effects, approval, blocking, and audit. Do not treat an NLU intent tool as an executable action.",
    }


def list_agent_tool_manifests() -> dict[str, dict[str, Any]]:
    """Return all specialist tool manifests keyed by agent route name."""

    return {agent_name: get_agent_tool_manifest(agent_name) for agent_name in AGENT_TOOL_GROUPS}


def agent_route_for_name(agent_name: str) -> str | None:
    """Map runtime agent names to manifest route names."""

    return AGENT_NAME_TO_ROUTE.get(agent_name) or (agent_name if agent_name in AGENT_TOOL_GROUPS else None)


def can_agent_use_mcp_tool(agent_name: str, tool_name: str) -> bool:
    """Return whether a known specialist agent may call a given MCP tool."""

    route = agent_route_for_name(agent_name)
    if route is None:
        return True
    manifest = get_agent_tool_manifest(route)
    return any(tool["name"] == tool_name for tool in manifest["mcp_tools"])
