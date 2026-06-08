"""
SkyOps detailed comment: Selects domain skills from Chinese operator text.

English note: skill selection happens before detailed planning. It chooses the
right domain playbook, while function-call tools classify the exact intent and
MCP tools provide executable backend capabilities.

中文说明：这里根据中文任务语义选择业务技能。
"""

from __future__ import annotations

from typing import Any

SKILL_CATALOG: dict[str, dict[str, Any]] = {
    "solar_inspection_skill": {
        "name": "光伏巡检技能",
        "description": "用于光伏板热斑、遮挡、缺陷识别和巡检报告生成。",
        "keywords": ["光伏", "热斑", "遮挡", "巡检", "太阳能板"],
        "default_site_id": "solar_site_A",
    },
    "security_patrol_skill": {
        "name": "安防巡逻技能",
        "description": "用于园区巡逻、异常目标发现和事件上报。",
        "keywords": ["巡逻", "安防", "入侵", "围栏", "异常目标"],
        "default_site_id": "security_site_A",
    },
    "mapping_skill": {
        "name": "测绘建图技能",
        "description": "用于区域航测、正射影像和三维建模任务。",
        "keywords": ["测绘", "建图", "正射", "三维", "航测"],
        "default_site_id": "mapping_site_A",
    },
}


def select_skill(message: str, context: dict) -> str:
    """Return the most likely skill id for a Chinese operator request."""

    if context.get("site_id") == "solar_site_A":
        return "solar_inspection_skill"
    for skill_id, skill in SKILL_CATALOG.items():
        if any(keyword in message for keyword in skill["keywords"]):
            return skill_id
    return "solar_inspection_skill"
