"""Compatibility helpers for legacy Chinese `意图-槽位` NLU strings."""

from __future__ import annotations

from app.llm_tools.tool_registry import display_name_to_intent_id, function_display_names, intent_to_function_map

INTENT_TO_FUNC = intent_to_function_map()
FUNC_TO_DISPLAY_NAME = function_display_names()
NAME_TO_INTENT_ID = display_name_to_intent_id()


def display_name_for_function(function_name: str) -> str:
    return FUNC_TO_DISPLAY_NAME.get(function_name, "未知")


def ids_for_display_name(display_name: str) -> tuple[str | None, str]:
    intent_id = NAME_TO_INTENT_ID.get(display_name)
    return intent_id, INTENT_TO_FUNC.get(intent_id, "Unknown") if intent_id else "Unknown"


def intent_id_for_function(function_name: str) -> str | None:
    for intent_id, func in INTENT_TO_FUNC.items():
        if func == function_name:
            return intent_id
    return None


def format_nlu(display_name: str, slots: dict[str, str]) -> str:
    """Return the legacy `intent-slot` string form used by older NLU services."""

    if not slots:
        return f"{display_name}-无"
    slot_text = ",".join(f"{key}:{value}" for key, value in slots.items())
    return f"{display_name}-{slot_text}"


def parse_legacy_nlu(nlu: str) -> tuple[str, dict[str, str]]:
    """Parse the legacy `意图-槽位` string into structured data."""

    parts = nlu.split("-")
    intent = parts[0] if parts else "未知"
    slots_str = "-".join(parts[1:]) if len(parts) > 1 else "无"
    slots: dict[str, str] = {}
    if slots_str != "无":
        for item in slots_str.split(","):
            if ":" in item:
                key, value = item.split(":", 1)
                slots[key] = value
    return intent, slots
