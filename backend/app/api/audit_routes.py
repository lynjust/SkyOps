"""Audit-log API routes.

English interview note:
- Audit logs are part of the safety story: blocked or approval-required actions
  should leave an operator-visible record.
- The API is read-only here because logs are written by repositories, MCP
  policy checks, and action-handling code.

中文说明：
- 审计日志用于记录阻断、审批、工具调用等安全相关事件。
- 这里仅提供读取接口，写入由 MCP/ActionRouter/仓储层完成。
"""

from fastapi import APIRouter

from app.repositories.in_memory import audit_repo

router = APIRouter(prefix="/api/audit", tags=["audit"])


@router.get("/logs")
def logs() -> list[dict]:
    """Return audit log entries for the dashboard audit page."""

    return [log.model_dump() for log in audit_repo.list()]
