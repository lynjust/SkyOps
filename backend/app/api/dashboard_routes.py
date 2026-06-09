"""Dashboard summary routes.

English interview note:
- The product is dashboard-first, not a full-screen chat application.
- This route aggregates high-level status cards used by the home dashboard:
  missions, fleet, alerts, approvals, and latest agent recommendations.

中文说明：
- SkyOps 的产品形态是运营 Dashboard 优先，而不是纯聊天页面。
- 该接口给首页状态卡片提供聚合数据。
"""

from fastapi import APIRouter

from app.services.dashboard_service import dashboard_summary

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])


@router.get("/summary")
def summary() -> dict:
    """Return the dashboard overview payload."""

    return dashboard_summary()
