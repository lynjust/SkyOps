"""
SkyOps detailed comment: Lightweight safety guard before dispatch simulation.

Borrowed idea / 借鉴点：参考代码在高风险指令前做天气、禁飞区和离线模式校验。
本 MVP 使用 mock guard，结构保留，方便将来接入 AMAP/MCP/UDP 状态。
"""

from __future__ import annotations

from typing import Any

RISKY_FUNCS = {"Drone_Takeoff", "Drone_Ascend", "Drone_Move", "Mission_Set_Route", "Mission_Start_Cruise"}
OFFLINE_ALLOWED_FUNCS = {
    "Drone_Land",
    "Drone_Hover",
    "Drone_Return_Home",
    "Safety_Emergency_Stop",
    "Query_Battery",
    "Query_Signal",
    "Query_GPS",
    "Query_Altitude_Distance",
    "Query_Flight_Status",
}


def run_guard(func_name: str, slots: dict[str, str]) -> dict[str, Any]:
    """Return a mock safety guard result for weather/no-fly/offline checks."""

    guard: dict[str, Any] = {
        "checked": False,
        "allowed": True,
        "reason": "",
        "weather": None,
        "no_fly": None,
        "offline_mode": False,
    }
    if func_name not in RISKY_FUNCS:
        return guard

    guard["checked"] = True
    weather = {"status": "ok", "flyable": True, "weather": "晴", "wind_power": "3级", "offline": True}
    no_fly = {"status": "ok", "is_no_fly_risk": False, "suggestion": "未命中明显禁飞风险", "offline": True}
    guard["weather"] = weather
    guard["no_fly"] = no_fly
    guard["offline_mode"] = bool(weather.get("offline") or no_fly.get("offline"))

    # 当前 MVP 严格离线策略：高风险动作如果无法完成真实联网校验，则不允许直接模拟执行。
    if guard["offline_mode"] and func_name not in OFFLINE_ALLOWED_FUNCS:
        guard["allowed"] = False
        guard["reason"] = "离线模式下无法完成安全校验，已拒绝高风险飞行指令"
    return guard