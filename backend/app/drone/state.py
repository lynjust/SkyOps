"""
SkyOps detailed comment: Thread-safe in-memory drone state manager.

English learning note:
- This module borrows the singleton state-manager idea from the reference code.
- It is intentionally in-memory for MVP, but it gives ActionRouter, UDP listeners,
  and dashboard APIs a shared snapshot of simulated drone state.
- The state is not a source of truth for a real aircraft; future adapters can
  replace it with PX4/RflySim/real-drone telemetry.

中文说明：这里保存模拟无人机状态，方便 Dashboard 和 ActionRouter 查看最近遥测/指令结果。
"""

from __future__ import annotations

import copy
import threading
import time
from typing import Any


class DroneStateManager:
    """Thread-safe singleton state holder for the MVP drone runtime snapshot."""

    _instance: "DroneStateManager | None" = None
    _instance_lock = threading.Lock()

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._state: dict[str, Any] = {
            "is_flying": False,
            "battery": None,
            "signal": None,
            "gps_status": "UNKNOWN",
            "gps_satellites": None,
            "altitude": 0.0,
            "distance": 0.0,
            "location": "",
            "speed": 0.0,
            "last_command": "",
            "last_command_status": "idle",
            "last_command_time": 0,
            "offline_mode": False,
            "network_ok": True,
            "updated_at": int(time.time()),
        }

    @classmethod
    def instance(cls) -> "DroneStateManager":
        """Return the process-wide state manager instance."""

        with cls._instance_lock:
            if cls._instance is None:
                cls._instance = cls()
        return cls._instance

    def update(self, patch: dict[str, Any]) -> None:
        """Merge a patch into the current drone state."""

        with self._lock:
            self._state.update(patch)
            self._state["updated_at"] = int(time.time())

    def update_from_telemetry(self, telemetry: dict[str, Any]) -> None:
        """Normalize telemetry fields from UDP or mock tools into state keys."""

        key_map = {
            "battery": "battery",
            "battery_percent": "battery",
            "signal": "signal",
            "link_quality": "signal",
            "gps_status": "gps_status",
            "gps_satellites": "gps_satellites",
            "altitude": "altitude",
            "altitude_m": "altitude",
            "distance": "distance",
            "distance_to_home_m": "distance",
            "location": "location",
            "speed": "speed",
            "ground_speed_mps": "speed",
            "is_flying": "is_flying",
        }
        patch = {target: value for source, value in telemetry.items() if (target := key_map.get(source))}
        if patch:
            self.update(patch)

    def apply_command_result(self, func_name: str, success: bool, slots: dict[str, Any]) -> None:
        """Update local state after a simulated command response."""

        patch: dict[str, Any] = {
            "last_command": func_name,
            "last_command_status": "ok" if success else "failed",
            "last_command_time": int(time.time()),
        }
        if success:
            if func_name == "Drone_Takeoff":
                patch["is_flying"] = True
                patch["altitude"] = float(slots.get("altitude", 10) or 10)
            elif func_name == "Drone_Land":
                patch["is_flying"] = False
                patch["altitude"] = 0.0
            elif func_name == "Drone_Ascend":
                patch["is_flying"] = True
                patch["altitude"] = float(self._state.get("altitude") or 0) + float(slots.get("distance", slots.get("height", 1)) or 1)
            elif func_name == "Drone_Descend":
                current_alt = float(self._state.get("altitude") or 0)
                patch["altitude"] = max(0.0, current_alt - float(slots.get("distance", slots.get("height", 1)) or 1))
            elif func_name == "Drone_Move":
                patch["is_flying"] = True
                patch["distance"] = float(self._state.get("distance") or 0) + float(slots.get("distance", 1) or 1)
        self.update(patch)

    def set_network(self, network_ok: bool, offline_mode: bool) -> None:
        """Record whether external safety services are reachable."""

        self.update({"network_ok": network_ok, "offline_mode": offline_mode})

    def snapshot(self) -> dict[str, Any]:
        """Return a deep copy so callers cannot mutate internal state."""

        with self._lock:
            return copy.deepcopy(self._state)


drone_state_manager = DroneStateManager.instance()