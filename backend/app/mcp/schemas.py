"""
SkyOps detailed comment: Implements the Mock MCP tool layer. This file documents how tool requests are represented, checked against policy, executed by deterministic mock handlers, and recorded for auditability.
"""

from app.domain.models import PermissionLevel, ToolCallResult

__all__ = ["PermissionLevel", "ToolCallResult"]
