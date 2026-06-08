"""
SkyOps detailed comment: Backward-compatible alias for older DMFactory imports.

English note: the preferred name is now ``ActionRouter`` because this layer maps
recognized intents to safe action responses. ``DMFactory`` remains only so older
reference-style code does not break immediately.

中文说明：推荐使用 ActionRouter，DMFactory 只是兼容旧命名。
"""

from app.action_router.router import ActionRouter, route_drone_action

DMFactory = ActionRouter

drone_dm = route_drone_action

__all__ = ["ActionRouter", "DMFactory", "drone_dm"]