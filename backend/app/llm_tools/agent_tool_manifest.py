"""
Per-agent tool manifests for SkyOps.

English:
- The full manifest is the backend permission boundary for one specialist
  agent. It may contain many tools because MCPGateway still needs the complete
  allow-list for policy checks.
- LLM prompts should use ``tool_filter.select_tools_for_agent`` to receive a
  smaller runtime manifest. That keeps tool selection closer to Codex/Claude
  style deferred disclosure while preserving the full backend contract.

中文：
- 完整 manifest 是每个专业 Agent 的工具权限边界，MCPGateway 会用它判断工具
  是否允许调用，所以这里保留完整目录。
- 真正塞给 LLM 的工具清单由 ``tool_filter`` 运行时粗筛，避免 200+ 工具一次
  性进入上下文。
"""

from __future__ import annotations

import re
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
        "canonical_tools": [_decorate_canonical_tool(tool.model_dump()) for tool in canonical_tools],
        "nlu_intent_tools": function_tools_for_agent(route),
        "function_tools": function_tools_for_agent(route),
        "mcp_tools": [_decorate_mcp_tool(tool) for tool in mcp_tools_for_agent(route)],
        "canonical_mappings": {
            function_name: mcp_name for function_name, mcp_name in mappings.items() if mcp_name in mcp_names
        },
        "dedupe_rule": "NLU intent tools are classifiers only. Use the mapped MCP tool for backend effects, approval, blocking, and audit. Do not treat an NLU intent tool as an executable action.",
    }


def namespace_for_tool(tool_name: str) -> str:
    """Return a stable namespace for dotted MCP/canonical tool names.

    English: namespaces group tools before LLM planning, similar to MCP server
    prefixes or provider-side tool groups. ``mission.build_mission_spec`` maps
    to ``mission``; ``qgc.plan.export_plan_file`` maps to ``qgc.plan``.
    中文：namespace 是工具粗筛的第一层分组，用于按业务域快速缩小工具池。
    """

    parts = [part for part in tool_name.split(".") if part]
    if not parts:
        return "general"
    if parts[0] == "qgc" and len(parts) >= 2:
        return ".".join(parts[:2])
    return parts[0]


def provider_tool_name(tool_name: str) -> str:
    """Return an OpenAI/Claude function-tool compatible alias.

    English: OpenAI-style function names are safest when they contain letters,
    digits, and underscores. Claude MCP tool names are commonly shown as
    ``mcp__server__tool``. The manifest exposes both aliases while preserving
    the canonical MCP name used by SkyOps traces.
    中文：外部模型工具名尽量用下划线，避免点号/特殊字符导致 provider schema
    不兼容；真实 MCP trace 仍保留原始 dotted name。
    """

    normalized = re.sub(r"[^0-9A-Za-z_]+", "_", tool_name).strip("_")
    return f"skyops_{normalized}" if normalized else "skyops_tool"


def claude_mcp_tool_name(tool_name: str) -> str:
    """Return a Claude-style MCP display alias."""

    namespace = namespace_for_tool(tool_name).replace(".", "_")
    leaf = tool_name
    prefix = f"{namespace}."
    if leaf.startswith(prefix):
        leaf = leaf[len(prefix):]
    leaf = re.sub(r"[^0-9A-Za-z_]+", "_", leaf).strip("_") or "tool"
    return f"mcp__skyops_{namespace}__{leaf}"


def _decorate_mcp_tool(tool: dict[str, Any]) -> dict[str, Any]:
    name = str(tool.get("name") or "")
    namespace = namespace_for_tool(name)
    return {
        **tool,
        "namespace": namespace,
        "domain": namespace,
        "canonical_name": name,
        "provider_name": provider_tool_name(name),
        "claude_mcp_name": claude_mcp_tool_name(name),
    }


def _decorate_canonical_tool(tool: dict[str, Any]) -> dict[str, Any]:
    name = str(tool.get("name") or "")
    mcp_name = str(tool.get("mcp_tool") or name)
    namespace = namespace_for_tool(mcp_name)
    return {
        **tool,
        "namespace": namespace,
        "domain": namespace,
        "provider_name": provider_tool_name(mcp_name),
        "claude_mcp_name": claude_mcp_tool_name(mcp_name),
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
