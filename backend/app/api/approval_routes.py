"""Human-approval API routes.

English interview note:
- Safety-critical and business-write actions create approval requests instead
  of executing directly.
- These endpoints let the dashboard list pending approvals and record operator
  approve/reject decisions.
- Approval storage is in-memory/local-file backed in the MVP, but the API shape
  matches a future persistent approval service.

中文说明：
- 安全关键动作不会直接执行，会先创建审批单。
- 这里提供待审批列表，以及批准/拒绝接口。
- MVP 使用内存/本地文件存储，接口形态方便未来替换成数据库服务。
"""

from fastapi import APIRouter

from app.repositories.in_memory import approval_repo

router = APIRouter(prefix="/api/approvals", tags=["approvals"])


@router.get("/pending")
def pending() -> list[dict]:
    """Return approvals waiting for operator action."""

    return [item.model_dump() for item in approval_repo.pending()]


@router.post("/{approval_id}/approve")
def approve(approval_id: str) -> dict:
    """Mark one approval request as approved."""

    return approval_repo.set_status(approval_id, "approved").model_dump()


@router.post("/{approval_id}/reject")
def reject(approval_id: str) -> dict:
    """Mark one approval request as rejected."""

    return approval_repo.set_status(approval_id, "rejected").model_dump()
