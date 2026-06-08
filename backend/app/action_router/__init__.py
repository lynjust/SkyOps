"""
SkyOps detailed comment: Public exports for the post-NLU action routing layer.

中文说明：新代码请使用 ActionRouter；旧 DMFactory 仅作为兼容别名保留。
"""

from app.action_router.router import ActionRouter, route_drone_action

__all__ = ["ActionRouter", "route_drone_action"]