"""
SkyOps detailed comment: Optional UDP command bridge and telemetry listener.

English learning note:
- This borrows the reference project's `DroneUDPBridge` idea.
- In SkyOps MVP, ActionRouter still defaults to simulated payloads and human approval.
- This bridge is an adapter building block for later RflySim/PX4/ArduPilot/real-drone integrations.

中文说明：UDP 桥是后续接仿真或真机的适配层，当前不会绕过审批直接控制无人机。
"""

from __future__ import annotations

import json
import socket
import threading
import time
import uuid
from typing import Any

from app.config import load_settings
from app.drone.state import DroneStateManager


class DroneUDPBridge:
    """Small UDP adapter that can send JSON commands and receive telemetry."""

    def __init__(self, host: str | None = None, port: int | None = None, telemetry_port: int | None = None, timeout: float = 1.2) -> None:
        settings = load_settings()
        self.host = host or settings.udp.host
        self.port = port or settings.udp.port
        self.telemetry_port = telemetry_port or self.port + 1
        self.timeout = timeout
        self._listen_started = False
        self._listen_lock = threading.Lock()
        self._stop_event = threading.Event()

    def send_command(self, command: str | None, args: dict[str, Any]) -> dict[str, Any]:
        """Send one UDP command and wait for an ACK.

        The method is intentionally explicit and is not called by default from
        ActionRouter. Safety-critical actions must still be approved first.
        """

        if not command:
            return {"ok": False, "error": "EMPTY_COMMAND"}
        payload = {
            "trace_id": str(uuid.uuid4()),
            "timestamp": int(time.time() * 1000),
            "command": command,
            "args": args or {},
        }
        message = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
                sock.settimeout(self.timeout)
                sock.sendto(message, (self.host, self.port))
                response_raw, _ = sock.recvfrom(4096)
            response_text = response_raw.decode("utf-8", errors="ignore")
            try:
                response_json = json.loads(response_text)
            except json.JSONDecodeError:
                response_json = {"raw": response_text}
            return {"ok": True, "target": f"{self.host}:{self.port}", "request": payload, "response": response_json}
        except socket.timeout:
            return {"ok": False, "error": "UDP_ACK_TIMEOUT", "target": f"{self.host}:{self.port}", "request": payload}
        except OSError as exc:
            return {"ok": False, "error": f"UDP_SEND_FAILED:{exc}", "target": f"{self.host}:{self.port}", "request": payload}

    def start_telemetry_listener(self, state_manager: DroneStateManager) -> None:
        """Start a daemon thread that listens for JSON telemetry packets."""

        with self._listen_lock:
            if self._listen_started:
                return
            self._listen_started = True
            thread = threading.Thread(target=self._listen_loop, args=(state_manager,), daemon=True)
            thread.start()

    def stop_telemetry_listener(self) -> None:
        """Ask the telemetry listener to stop."""

        self._stop_event.set()

    def _listen_loop(self, state_manager: DroneStateManager) -> None:
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            sock.bind(("0.0.0.0", self.telemetry_port))
            sock.settimeout(1.0)
        except OSError:
            return

        with sock:
            while not self._stop_event.is_set():
                try:
                    raw, _ = sock.recvfrom(8192)
                except socket.timeout:
                    continue
                except OSError:
                    continue
                try:
                    payload = json.loads(raw.decode("utf-8", errors="ignore"))
                except json.JSONDecodeError:
                    continue
                if isinstance(payload, dict):
                    state_manager.update_from_telemetry(payload)


drone_udp_bridge = DroneUDPBridge()