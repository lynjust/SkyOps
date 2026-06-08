"""
SkyOps detailed comment: UDP command mapping for drone action functions.

Borrowed idea / 借鉴点：参考代码把 NLU function 映射成 UDP command。当前 MVP 只生成
payload，不真正下发到飞控；后续可接 DroneUDPBridge。
"""

from __future__ import annotations

from typing import Any

UDP_COMMAND_MAP = {
    "Drone_Takeoff": "takeoff",
    "Drone_Land": "land",
    "Drone_Hover": "hover",
    "Drone_Ascend": "move",
    "Drone_Descend": "move",
    "Drone_Move": "move",
    "Drone_Turn": "turn",
    "Drone_Return_Home": "return_home",
    "Camera_Take_Photo": "camera_photo",
    "Camera_Start_Record": "camera_record_start",
    "Camera_Stop_Record": "camera_record_stop",
    "Gimbal_Control": "gimbal_control",
    "Camera_Zoom": "camera_zoom",
    "Mission_Set_Route": "mission_set_route",
    "Mission_Start_Cruise": "mission_start",
    "Mission_Save": "mission_save",
    "Safety_Emergency_Stop": "emergency_stop",
    "Safety_Obstacle_Avoidance": "obstacle_avoidance",
}


def build_udp_payload(func_name: str, slots: dict[str, str]) -> tuple[str | None, dict[str, Any]]:
    """Build a simulated UDP payload from a canonical function and slots."""

    command = UDP_COMMAND_MAP.get(func_name)
    args: dict[str, Any] = dict(slots)
    if func_name == "Drone_Ascend":
        args["direction"] = "up"
    elif func_name == "Drone_Descend":
        args["direction"] = "down"
    return command, args