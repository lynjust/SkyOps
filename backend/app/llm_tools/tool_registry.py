"""Unified SkyOps tool registry facade.

This module is the public entry point for all tool metadata used by agents:
- intent tools for LLM function calling,
- MCP/backend capability descriptors,
- canonical permission and execution metadata,
- per-agent allowed tool manifests,
- recall catalogs for keyword or small-model retrieval.

Older modules remain as compatibility adapters, but new code should import from
this file so tool selection, tool execution boundaries, and docs stay aligned.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal

from app.llm_tools.canonical_tool_registry import (
    CANONICAL_TOOLS,
    NLU_INTENTS,
    CanonicalTool,
    NluIntent,
    canonical_tools_for_agent,
    display_name_to_intent_id,
    function_display_names,
    function_to_mcp_mapping,
    function_tool_schemas,
    function_tools_for_agent,
    intent_to_function_map,
    list_canonical_tools,
    list_nlu_intents,
    local_intent_rules,
    mcp_tools_for_agent,
    slot_schema,
)
from app.llm_tools.mcp_tools.catalog import MCP_TOOL_CATALOG, TOOL_DESCRIPTORS

ToolSchemaKind = Literal["intent_function", "mcp"]


@dataclass(frozen=True)
class UnifiedToolSchema:
    """Provider-neutral tool schema record for registry inspection and recall."""

    name: str
    kind: ToolSchemaKind
    description: str
    input_schema: dict[str, Any]
    examples: list[dict[str, Any]]
    permission_level: str
    execution_mode: str
    canonical_tool: str | None
    mcp_tool: str | None
    keywords: list[str]

    def model_dump(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "kind": self.kind,
            "description": self.description,
            "input_schema": self.input_schema,
            "input_examples": self.examples,
            "permission_level": self.permission_level,
            "execution_mode": self.execution_mode,
            "canonical_tool": self.canonical_tool,
            "mcp_tool": self.mcp_tool,
            "keywords": self.keywords,
        }


def _intent_input_schema(intent: NluIntent) -> dict[str, Any]:
    return {
        "type": "object",
        "properties": {
            name: {"type": "string", "description": description}
            for name, description in intent.slots.items()
        },
        "required": [],
    }


def _canonical_for_intent(intent: NluIntent) -> CanonicalTool | None:
    return CANONICAL_TOOLS.get(intent.canonical_tool or "")


def unified_intent_tools() -> list[UnifiedToolSchema]:
    """Return intent-selection tools in a provider-neutral schema."""

    tools: list[UnifiedToolSchema] = []
    for intent in NLU_INTENTS.values():
        canonical = _canonical_for_intent(intent)
        tools.append(
            UnifiedToolSchema(
                name=intent.function_name,
                kind="intent_function",
                description=intent.description,
                input_schema=_intent_input_schema(intent),
                examples=canonical.examples if canonical else [],
                permission_level=canonical.permission_level.value if canonical else "L5_FORBIDDEN",
                execution_mode=canonical.execution_mode if canonical else "blocked",
                canonical_tool=intent.canonical_tool,
                mcp_tool=canonical.mcp_tool if canonical else None,
                keywords=intent.keywords,
            )
        )
    return tools


def unified_mcp_tools() -> list[UnifiedToolSchema]:
    """Return MCP/backend tools in the same inspection shape."""

    reverse = {tool.mcp_tool: tool for tool in CANONICAL_TOOLS.values() if tool.mcp_tool}
    tools: list[UnifiedToolSchema] = []
    for descriptor in TOOL_DESCRIPTORS.values():
        canonical = reverse.get(descriptor.name)
        tools.append(
            UnifiedToolSchema(
                name=descriptor.name,
                kind="mcp",
                description=descriptor.description,
                input_schema=canonical.parameter_schema if canonical else {},
                examples=canonical.examples if canonical else [],
                permission_level=descriptor.permission_level.value,
                execution_mode=canonical.execution_mode if canonical else "mock_execute",
                canonical_tool=canonical.name if canonical else None,
                mcp_tool=descriptor.name,
                keywords=[],
            )
        )
    return tools


def list_unified_tools(kind: ToolSchemaKind | None = None) -> list[dict[str, Any]]:
    """Return all tool records, optionally filtered by type."""

    tools = unified_intent_tools() + unified_mcp_tools()
    if kind is not None:
        tools = [tool for tool in tools if tool.kind == kind]
    return [tool.model_dump() for tool in tools]


def intent_recall_catalog() -> list[dict[str, Any]]:
    """Compact catalog for keyword or small-model intent tool recall."""

    return [
        {
            "function_name": intent.function_name,
            "display_name": intent.display_name,
            "description": intent.description,
            "slots": list(intent.slots),
            "keywords": intent.keywords,
            "canonical_tool": intent.canonical_tool,
        }
        for intent in NLU_INTENTS.values()
    ]


def openai_intent_tools_for_names(names: list[str], allowed_tools: list[dict[str, Any]] | None = None) -> list[dict[str, Any]]:
    """Return OpenAI-compatible intent function tools filtered by function name."""

    name_set = set(names)
    source_tools = allowed_tools or function_tool_schemas()
    return [tool for tool in source_tools if tool["function"]["name"] in name_set]


__all__ = [
    "CANONICAL_TOOLS",
    "MCP_TOOL_CATALOG",
    "NLU_INTENTS",
    "TOOL_DESCRIPTORS",
    "CanonicalTool",
    "NluIntent",
    "ToolSchemaKind",
    "UnifiedToolSchema",
    "canonical_tools_for_agent",
    "display_name_to_intent_id",
    "function_display_names",
    "function_to_mcp_mapping",
    "function_tool_schemas",
    "function_tools_for_agent",
    "intent_recall_catalog",
    "intent_to_function_map",
    "list_canonical_tools",
    "list_nlu_intents",
    "list_unified_tools",
    "local_intent_rules",
    "mcp_tools_for_agent",
    "openai_intent_tools_for_names",
    "slot_schema",
    "unified_intent_tools",
    "unified_mcp_tools",
]
