"""
SkyOps detailed comment: Future and current domain skills live in this package.

English note: skills are higher-level domain playbooks, not low-level tools. A
skill can select function tools, MCP tools, prompts, and workflow defaults for a
specific operation such as solar inspection.

中文说明：skill 是“业务能力包”，后续可继续添加巡检、安防、测绘等技能。
"""

from app.llm_tools.skills.skill_registry import SKILL_CATALOG, select_skill

__all__ = ["SKILL_CATALOG", "select_skill"]
