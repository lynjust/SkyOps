"""
SkyOps detailed comment: Exposes a FastAPI route module. Each endpoint is intentionally thin: it validates HTTP input, delegates business logic to agents or services, and returns structured data for the dashboard.
"""

from fastapi import APIRouter

from app.repositories.in_memory import approval_repo

router = APIRouter(prefix="/api/approvals", tags=["approvals"])


@router.get("/pending")
def pending() -> list[dict]:
    return [item.model_dump() for item in approval_repo.pending()]


@router.post("/{approval_id}/approve")
def approve(approval_id: str) -> dict:
    return approval_repo.set_status(approval_id, "approved").model_dump()


@router.post("/{approval_id}/reject")
def reject(approval_id: str) -> dict:
    return approval_repo.set_status(approval_id, "rejected").model_dump()
