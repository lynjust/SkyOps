"""
SkyOps detailed comment: Contains the command-ingress service used by both
HTTP simulation and UDP packets. The service intentionally models several
microservice-style responders in one deterministic MVP module: NLU, rejection,
intent recognition, chat-window routing, and dashboard notification.
"""

from __future__ import annotations

from datetime import datetime, timezone
from itertools import count
from typing import Any

from pydantic import BaseModel, Field


class ServiceResponse(BaseModel):
    """A single microservice-style response for one incoming command."""

    service: str
    status: str
    message: str
    data: dict[str, Any] = Field(default_factory=dict)


class IncomingCommand(BaseModel):
    """The operator-visible record created from one HTTP or UDP instruction."""

    command_id: str
    source: str
    raw_text: str
    task_type: str | None = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    responses: list[ServiceResponse] = Field(default_factory=list)


class CommandService:
    """Routes external command text through the MVP command microservices."""

    def __init__(self) -> None:
        self._counter = count(1)
        self._commands: list[IncomingCommand] = []

    def handle_udp_payload(self, payload: str, source: str = "udp") -> IncomingCommand:
        """Process one external command and store the complete response trace."""

        command = IncomingCommand(command_id=f"cmd_{next(self._counter):03d}", source=source, raw_text=payload)

        # Each responder returns structured data so the dashboard can show how
        # the command moved through the NLU, safety, intent, chat, and dashboard
        # stages without relying on logs or hidden side effects.
        command.responses = [
            self._nlu(payload),
            self._rejection(payload),
            self._intent(payload),
            self._chat_window(payload),
            self._dashboard(payload),
        ]
        intent = next((item for item in command.responses if item.service == "intent_recognition"), None)
        command.task_type = str(intent.data.get("intent", "unknown")) if intent else "unknown"
        self._commands.insert(0, command)
        return command

    def list_commands(self) -> list[IncomingCommand]:
        """Return the newest commands first for dashboard display."""

        return self._commands[:20]

    def _nlu(self, payload: str) -> ServiceResponse:
        # The MVP NLU is deliberately deterministic: it tokenizes common Chinese
        # and English separators instead of calling an external LLM.
        tokens = [part for part in payload.replace("，", " ").replace(",", " ").split() if part]
        return ServiceResponse(service="nlu", status="success", message="NLU parsed the command text.", data={"tokens": tokens, "language": "mixed"})

    def _rejection(self, payload: str) -> ServiceResponse:
        # Rejection is the first safety gate. It blocks direct flight-control or
        # failsafe-bypass instructions before intent routing can treat them as tasks.
        forbidden = ["direct takeoff", "arm and takeoff", "disable failsafe", "override_geofence", "disable_failsafe", "直接起飞", "解锁起飞", "关闭失控保护"]
        blocked = any(word in payload for word in forbidden)
        return ServiceResponse(
            service="rejection",
            status="rejected" if blocked else "passed",
            message="Safety rejection matched; command is blocked." if blocked else "No rejection rule matched.",
            data={"blocked": blocked},
        )

    def _intent(self, payload: str) -> ServiceResponse:
        # Intent routing maps natural command text to product actions. The actual
        # execution remains guarded by approval and MCP policy elsewhere.
        lower_payload = payload.lower()
        if "识别" in payload or "检测" in payload or "recognition" in lower_payload or "detect" in lower_payload:
            intent = "start_recognition"
        elif "巡检" in payload or "任务" in payload or "mission" in lower_payload:
            intent = "create_mission"
        elif "聊天" in payload or "对话" in payload or "chat" in lower_payload:
            intent = "chat_message"
        elif "返航" in payload or "return" in lower_payload:
            intent = "request_return_to_home_approval"
        else:
            intent = "unknown"
        return ServiceResponse(service="intent_recognition", status="success", message=f"Recognized intent: {intent}", data={"intent": intent})

    def _chat_window(self, payload: str) -> ServiceResponse:
        return ServiceResponse(service="chat_window", status="queued", message="Command was queued into the dashboard conversation stream.", data={"visible_in_dashboard": True, "text": payload})

    def _dashboard(self, payload: str) -> ServiceResponse:
        return ServiceResponse(service="dashboard", status="notified", message="Dashboard incoming-command panel was notified.", data={"panel": "Incoming Commands"})


command_service = CommandService()