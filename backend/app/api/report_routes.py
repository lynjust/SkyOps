"""Inspection report API routes.

English interview note:
- Reports are draft artifacts generated from flight/inspection context.
- The route delegates to ``ReportAgent``, which calls MCP and evaluator hooks.
- Report work is not flight control; it is safe L2 draft output for operator
  review.

中文说明：
- 这里提供报告草稿生成和读取接口。
- 生成逻辑委托给 ReportAgent，并经过 evaluator 校验。
- 报告属于草稿输出，不涉及飞控。
"""

from fastapi import APIRouter

from app.agents.report_agent import ReportAgent
from app.repositories.in_memory import report_repo

router = APIRouter(tags=["reports"])


@router.post("/api/flights/{flight_id}/reports")
async def create_report(flight_id: str) -> dict:
    """Generate a draft report for one flight."""

    return await ReportAgent().run({"flight_id": flight_id})


@router.get("/api/reports/{report_id}")
def get_report(report_id: str) -> dict:
    """Return one stored report, preserving the existing 200/not-found shape."""

    report = report_repo.get_report(report_id)
    return report.model_dump() if report else {"detail": "not found"}
