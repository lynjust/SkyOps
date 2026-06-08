"""
SkyOps detailed comment: Exposes a FastAPI route module. Each endpoint is intentionally thin: it validates HTTP input, delegates business logic to agents or services, and returns structured data for the dashboard.
"""

from fastapi import APIRouter

from app.repositories.in_memory import audit_repo

router = APIRouter(prefix="/api/audit", tags=["audit"])


@router.get("/logs")
def logs() -> list[dict]:
    return [log.model_dump() for log in audit_repo.list()]
