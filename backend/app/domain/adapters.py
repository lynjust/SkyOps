"""
SkyOps detailed comment: Defines core SkyOps domain contracts. The models and adapter interfaces in this file describe stable data boundaries between the dashboard, agents, MCP tools, and future drone integrations.
"""

from __future__ import annotations

from typing import Protocol


class DroneAdapter(Protocol):
    async def get_state(self, drone_id: str) -> dict:
        ...

    async def guarded_command(self, command: str, arguments: dict) -> dict:
        ...

    async def decode_mavlink(self, payload: bytes | str) -> dict:
        ...

    async def inspect_stream(self, arguments: dict) -> dict:
        ...

    async def simulate_mission_upload(self, mission: dict) -> dict:
        ...

    async def simulate_mission_download(self, arguments: dict) -> dict:
        ...


class MockDroneAdapter:
    async def get_state(self, drone_id: str) -> dict:
        return {"drone_id": drone_id, "status": "online"}

    async def guarded_command(self, command: str, arguments: dict) -> dict:
        return {"command": command, "status": "approval_required", "arguments": arguments}

    async def decode_mavlink(self, payload: bytes | str) -> dict:
        return {"payload": str(payload), "message_name": "MOCK_MESSAGE", "implemented": False}

    async def inspect_stream(self, arguments: dict) -> dict:
        return {"messages": [], "loss_percent": 0, "implemented": False, "arguments": arguments}

    async def simulate_mission_upload(self, mission: dict) -> dict:
        return {"status": "simulated", "implemented": False, "mission": mission}

    async def simulate_mission_download(self, arguments: dict) -> dict:
        return {"status": "simulated", "implemented": False, "mission": {}, "arguments": arguments}


class RflySimAdapter(MockDroneAdapter):
    """Future RflySim bridge.

    This adapter must remain behind MCPGateway and ToolPolicy. Until concrete
    simulator integration is added, it inherits safe mock behavior.
    """

    pass


class PX4SITLAdapter(MockDroneAdapter):
    pass


class ArduPilotAdapter(MockDroneAdapter):
    pass


class RealDroneAdapter(MockDroneAdapter):
    pass
