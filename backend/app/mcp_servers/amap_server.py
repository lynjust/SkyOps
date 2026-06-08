# -*- coding: utf-8 -*-
"""
Optional FastMCP server exposing AMap/Gaode tools.

English learning note:
- This file is for future standalone MCP experiments.
- The main SkyOps backend currently calls the same tool logic through MCPGateway
  so permissions and audit logs remain centralized.

中文说明：可选高德 MCP Server。主程序默认不直接启动它。
"""

from __future__ import annotations

from typing import Any

try:
    from mcp.server.fastmcp import FastMCP
except ImportError as exc:  # pragma: no cover - optional dependency.
    raise RuntimeError("Optional dependency `mcp` is required to run this FastMCP server.") from exc

from app.llm_tools.mcp_tools.amap_tools import maps_check_no_fly_zone, maps_geo, maps_regeocode, maps_weather, weather_flyability

mcp = FastMCP("skyops-amap-maps")


@mcp.tool()
def maps_regeocode_tool(location: str) -> dict[str, Any]:
    """将高德经纬度坐标转换为行政区划地址信息。"""

    return maps_regeocode({"location": location})


@mcp.tool()
def maps_geo_tool(address: str, city: str | None = None) -> dict[str, Any]:
    """将结构化地址或地标转换为经纬度坐标。"""

    return maps_geo({"address": address, "city": city})


@mcp.tool()
def maps_weather_tool(city: str, date: str) -> dict[str, Any]:
    """查询指定城市和日期的高德天气。"""

    return maps_weather({"city": city, "date": date})


@mcp.tool()
def weather_flyability_tool(city: str, date: str) -> dict[str, Any]:
    """基于天气和风力判断无人机是否适飞。"""

    return weather_flyability({"city": city, "date": date})


@mcp.tool()
def maps_check_no_fly_zone_tool(location: str, radius: int = 3000) -> dict[str, Any]:
    """基于周边 POI 检索机场/军事/敏感区域风险。"""

    return maps_check_no_fly_zone({"location": location, "radius": radius})


if __name__ == "__main__":
    mcp.run(transport="stdio")
