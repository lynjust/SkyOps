"""
SkyOps detailed comment: Contains backend service logic shared by routes and agents. These comments describe the service state, orchestration decisions, and how user-visible dashboard data is produced.
"""

from __future__ import annotations

import asyncio
import socket
from asyncio import Task

from app.services.command_service import command_service


class UDPCommandListener:
    def __init__(self) -> None:
        self._task: Task[None] | None = None
        self._socket: socket.socket | None = None

    async def start(self, host: str, port: int) -> None:
        if self._task and not self._task.done():
            return
        self._socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self._socket.setblocking(False)
        self._socket.bind((host, port))
        self._task = asyncio.create_task(self._listen())

    async def stop(self) -> None:
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        if self._socket:
            self._socket.close()
            self._socket = None

    async def _listen(self) -> None:
        if not self._socket:
            return
        loop = asyncio.get_running_loop()
        while True:
            data, address = await loop.sock_recvfrom(self._socket, 4096)
            payload = data.decode("utf-8", errors="replace").strip()
            if payload:
                command_service.handle_udp_payload(payload, source=f"udp://{address[0]}:{address[1]}")


udp_listener = UDPCommandListener()
