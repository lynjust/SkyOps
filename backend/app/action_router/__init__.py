"""
SkyOps detailed comment: Public exports for the post-NLU action routing layer.

中文说明：NLU 后的动作路由统一使用 ActionRouter，不再保留旧 DMFactory 兼容层。
"""

from app.action_router.router import ActionRouter, route_drone_action

__all__ = ["ActionRouter", "route_drone_action"]
