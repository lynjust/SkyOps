"""Compatibility exports for intent function-call schemas.

The canonical tool registry is the source of truth. This package remains only
for old imports that expect ``app.llm_tools.function_tools`` constants.
"""

from app.llm_tools.tool_registry import (
    display_name_to_intent_id,
    function_display_names,
    function_tool_schemas,
    intent_to_function_map,
    slot_schema,
)

INTENT_TO_FUNC = intent_to_function_map()
FUNC_TO_DISPLAY_NAME = function_display_names()
NAME_TO_INTENT_ID = display_name_to_intent_id()
SLOT_SCHEMA = slot_schema()
FUNCTION_TOOLS = function_tool_schemas()

__all__ = ["FUNCTION_TOOLS", "FUNC_TO_DISPLAY_NAME", "INTENT_TO_FUNC", "NAME_TO_INTENT_ID", "SLOT_SCHEMA"]
