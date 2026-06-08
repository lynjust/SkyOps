"""
SkyOps detailed comment: SkyOps source module with comments describing its role in the MVP dashboard, agent orchestration, mock-tool safety model, or operator workflow.
"""

from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware

from app.api import agent_routes, approval_routes, audit_routes, command_routes, conversation_routes, dashboard_routes, fleet_routes, mcp_routes, mission_routes, report_routes, telemetry_routes
from app.config import load_settings
from app.services.udp_service import udp_listener

app = FastAPI(title="SkyOps Agent API", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173", "http://localhost:8000", "http://127.0.0.1:8000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(agent_routes.router)
app.include_router(mcp_routes.router)
app.include_router(dashboard_routes.router)
app.include_router(mission_routes.router)
app.include_router(fleet_routes.router)
app.include_router(telemetry_routes.router)
app.include_router(report_routes.router)
app.include_router(approval_routes.router)
app.include_router(audit_routes.router)
app.include_router(command_routes.router)
app.include_router(conversation_routes.router)


@app.on_event("startup")
async def start_udp_listener() -> None:
    settings = load_settings()
    if settings.udp.enabled:
        await udp_listener.start(settings.udp.host, settings.udp.port)


@app.on_event("shutdown")
async def stop_udp_listener() -> None:
    await udp_listener.stop()


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}

FRONTEND_DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"
if FRONTEND_DIST.exists():
    app.mount("/assets", StaticFiles(directory=FRONTEND_DIST / "assets"), name="frontend-assets")

    @app.get("/")
    def frontend_index() -> FileResponse:
        return FileResponse(FRONTEND_DIST / "index.html")

