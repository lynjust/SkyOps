"""
SkyOps detailed comment: Exposes a FastAPI route module. Each endpoint is intentionally thin: it validates HTTP input, delegates business logic to agents or services, and returns structured data for the dashboard.
"""

from fastapi import APIRouter

from app.agents.report_agent import ReportAgent
from app.repositories.in_memory import report_repo

router = APIRouter(tags=["reports"])


@router.post("/api/flights/{flight_id}/reports")
async def create_report(flight_id: str) -> dict:
    return await ReportAgent().run({"flight_id": flight_id})


@router.get("/api/reports/{report_id}")
def get_report(report_id: str) -> dict:
    report = report_repo.get_report(report_id)
    return report.model_dump() if report else {"detail": "not found"}
