"""
SkyOps detailed comment: Defines a SkyOps agent module. The comments in this file explain the agent responsibility, the mock tool calls it may perform, and the safety boundary that prevents autonomous flight-control actions during the MVP.
"""

from __future__ import annotations

from typing import Any


class BaseAgent:
    name: str = "base_agent"

    async def run(self, context: dict[str, Any]) -> dict[str, Any]:
        raise NotImplementedError
