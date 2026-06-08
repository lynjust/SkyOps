"""
SkyOps detailed comment: Dispatchable tool catalog with profile aliases.

Borrowed idea / 借鉴点：参考代码中把核心工具扩展为 std/safe/fast/survey 等运行策略别名，
这样前端或调度层可以选择同一个 canonical tool 的不同执行策略。
"""

from __future__ import annotations

from collections import Counter
from copy import deepcopy
from typing import Any

from app.llm_tools.tool_registry import function_tool_schemas

PROFILE_VARIANTS = [
    ("std", "标准执行策略"),
    ("safe", "保守安全策略"),
    ("fast", "快速执行策略"),
    ("survey", "巡检执行策略"),
    ("inspect", "精检执行策略"),
    ("night", "夜航执行策略"),
    ("training", "训练执行策略"),
    ("demo", "演示执行策略"),
    ("emergency", "应急执行策略"),
]


def category_for(function_name: str) -> str:
    """Classify a function name into an operator-facing category."""

    if function_name.startswith("Drone_"):
        return "飞行控制"
    if function_name.startswith("Camera_") or function_name.startswith("Gimbal_"):
        return "相机控制"
    if function_name.startswith("Mission_"):
        return "导航规划"
    if function_name.startswith("Environment_"):
        return "环境感知"
    if function_name.startswith("Safety_"):
        return "安全告警"
    if function_name.startswith("Query_"):
        return "数据查询"
    return "系统设置"


def base_tools() -> list[dict[str, Any]]:
    """Convert function-call schemas into dispatchable catalog entries."""

    items: list[dict[str, Any]] = []
    for tool in function_tool_schemas():
        fn = tool.get("function", {})
        name = fn.get("name")
        if not name:
            continue
        items.append(
            {
                "tool_name": str(name),
                "canonical_name": str(name),
                "profile": "core",
                "category": category_for(str(name)),
                "description": fn.get("description", ""),
                "parameters": fn.get("parameters", {}),
            }
        )
    return items


def build_catalog() -> list[dict[str, Any]]:
    """Build core tools plus profile aliases such as Drone_Move@safe."""

    catalog: list[dict[str, Any]] = []
    for base in base_tools():
        catalog.append(base)
        for profile_code, profile_desc in PROFILE_VARIANTS:
            alias = deepcopy(base)
            alias["tool_name"] = f'{base["canonical_name"]}@{profile_code}'
            alias["profile"] = profile_code
            alias["profile_desc"] = profile_desc
            alias["description"] = f'{base["description"]}（{profile_desc}）'
            catalog.append(alias)
    return catalog


_CATALOG = build_catalog()
_TOOL_MAP = {item["tool_name"]: item for item in _CATALOG}


def get_tool_catalog() -> list[dict[str, Any]]:
    """Return a deep copy of all dispatchable tool aliases."""

    return deepcopy(_CATALOG)


def get_tool_catalog_meta() -> dict[str, Any]:
    """Return catalog statistics for dashboards or debugging."""

    counter = Counter(item["category"] for item in _CATALOG)
    return {
        "total_tools": len(_CATALOG),
        "core_tools": len([item for item in _CATALOG if item["profile"] == "core"]),
        "variant_profiles": [code for code, _ in PROFILE_VARIANTS],
        "categories": dict(counter),
    }


def resolve_tool_name(tool_name: str) -> dict[str, Any] | None:
    """Resolve a requested alias to its canonical tool definition."""

    if not tool_name:
        return None
    item = _TOOL_MAP.get(tool_name) or _TOOL_MAP.get(tool_name.strip())
    return deepcopy(item) if item is not None else None
