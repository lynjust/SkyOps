"""
SkyOps detailed comment: Loads YAML scenario files for deterministic replay.

English learning note: scenario files are external fixtures, so this loader keeps
path handling tolerant. It first tries the caller-provided path, then falls back
to the repository-level ``scenarios`` directory. That makes tests and CLI usage
work from different current working directories.

中文说明：场景文件通常放在项目根目录 scenarios/ 下。
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml


def load_scenario(path: str | Path) -> dict[str, Any]:
    """Load one YAML scenario from an explicit path or the workspace scenarios folder."""

    scenario_path = Path(path)
    if not scenario_path.exists():
        workspace_root = Path(__file__).resolve().parents[3]
        fallback_path = workspace_root / "scenarios" / scenario_path.name
        if fallback_path.exists():
            scenario_path = fallback_path

    with scenario_path.open("r", encoding="utf-8") as file:
        return yaml.safe_load(file)