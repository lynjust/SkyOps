"""
SkyOps detailed comment: AMap/Gaode map tools adapted for SkyOps MCP usage.

English learning note:
- The reference code used a standalone FastMCP server. For the MVP we expose the
  same useful capabilities as Python functions behind the existing MCP Gateway,
  so permissions, approvals, and audit logs stay centralized.
- These tools are optional. Without an AMap key they return structured failures
  instead of breaking agent workflows.

中文说明：这里借鉴高德地图工具，重点保留天气适飞、禁飞风险、地理编码/逆地理编码。
"""

from __future__ import annotations

import os
import re
from typing import Any
from urllib import parse, request as urllib_request
from urllib.error import URLError

AMAP_BASE_URL = "https://restapi.amap.com"


def amap_api_key() -> str:
    """Read the AMap key from environment; config.ini can set it later if needed."""

    return os.getenv("AMAP_MAPS_API_KEY", "")


def extract_wind_level(wind_power: str) -> int:
    """Parse Chinese wind-power text such as `3级` or `5-6级` into an integer level."""

    numbers = re.findall(r"\d+", str(wind_power or ""))
    if not numbers:
        return 0
    return max(int(item) for item in numbers)


def _get_json(path: str, params: dict[str, Any], timeout: float = 2.0) -> dict[str, Any]:
    """Call one AMap HTTP GET endpoint and return JSON or a structured error."""

    key = amap_api_key()
    if not key:
        return {"status": "failed", "error": "Missing AMAP_MAPS_API_KEY", "offline": True}
    query = {"key": key, **{k: v for k, v in params.items() if v is not None}}
    url = f"{AMAP_BASE_URL}{path}?{parse.urlencode(query)}"
    try:
        with urllib_request.urlopen(url, timeout=timeout) as response:
            return dict(__http_status=response.status, **_decode_json(response.read()))
    except (OSError, URLError) as exc:
        return {"status": "failed", "error": f"Request failed: {exc}", "offline": True}


def _decode_json(raw: bytes) -> dict[str, Any]:
    import json

    try:
        payload = json.loads(raw.decode("utf-8"))
        return payload if isinstance(payload, dict) else {"raw": payload}
    except json.JSONDecodeError as exc:
        return {"status": "failed", "error": f"JSON decode failed: {exc}", "offline": True}


def maps_regeocode(arguments: dict[str, Any]) -> dict[str, Any]:
    """Convert a longitude,latitude coordinate into administrative address data."""

    data = _get_json("/v3/geocode/regeo", {"location": arguments.get("location")})
    if data.get("status") != "1":
        return {"status": "failed", "error": data.get("info") or data.get("infocode") or data.get("error"), "offline": data.get("offline", False)}
    component = data.get("regeocode", {}).get("addressComponent", {})
    return {
        "status": "ok",
        "province": component.get("province"),
        "city": component.get("city"),
        "district": component.get("district"),
    }


def maps_geo(arguments: dict[str, Any]) -> dict[str, Any]:
    """Convert a structured address or landmark into longitude,latitude coordinates."""

    data = _get_json("/v3/geocode/geo", {"address": arguments.get("address"), "city": arguments.get("city")})
    if data.get("status") != "1":
        return {"status": "failed", "error": data.get("info") or data.get("infocode") or data.get("error"), "offline": data.get("offline", False)}
    results = []
    for geo in data.get("geocodes", []):
        results.append(
            {
                "country": geo.get("country"),
                "province": geo.get("province"),
                "city": geo.get("city"),
                "district": geo.get("district"),
                "adcode": geo.get("adcode"),
                "location": geo.get("location"),
                "level": geo.get("level"),
            }
        )
    return {"status": "ok", "results": results}


def maps_weather(arguments: dict[str, Any]) -> dict[str, Any]:
    """Query AMap forecast weather for one city/adcode and date."""

    city = str(arguments.get("city") or "北京")
    date = str(arguments.get("date") or "")
    data = _get_json("/v3/weather/weatherInfo", {"city": city, "extensions": "all"})
    if data.get("status") != "1":
        return {"status": "failed", "error": data.get("info") or data.get("infocode") or data.get("error"), "offline": data.get("offline", False)}
    forecasts = data.get("forecasts", [])
    if not forecasts:
        return {"status": "failed", "error": "No forecast data", "offline": False}
    casts = forecasts[0].get("casts", [])
    selected = None
    for cast in casts:
        if not date or cast.get("date") == date:
            selected = cast
            break
    selected = selected or (casts[0] if casts else {})
    return {
        "status": "ok",
        "city": forecasts[0].get("city", city),
        "date": selected.get("date", date),
        "weather": selected.get("dayweather", ""),
        "temperature": selected.get("daytemp"),
        "wind_direction": selected.get("daywind"),
        "wind_power": selected.get("daypower", ""),
    }


def weather_flyability(arguments: dict[str, Any]) -> dict[str, Any]:
    """Return a drone flyability suggestion based on weather and wind level."""

    weather = maps_weather(arguments)
    if weather.get("status") != "ok":
        return weather
    weather_text = str(weather.get("weather", ""))
    wind_power = str(weather.get("wind_power", ""))
    wind_level = extract_wind_level(wind_power)
    risky_keywords = ["雨", "雪", "雷", "暴", "冰雹", "沙尘"]
    bad_weather = any(word in weather_text for word in risky_keywords)
    high_wind = wind_level >= 6
    reasons = []
    if bad_weather:
        reasons.append(f"天气包含高风险条件:{weather_text}")
    if high_wind:
        reasons.append(f"风力偏大:{wind_power}")
    return {
        "status": "ok",
        "city": weather.get("city"),
        "date": weather.get("date"),
        "weather": weather_text,
        "wind_power": wind_power,
        "temperature": weather.get("temperature"),
        "flyable": not reasons,
        "reasons": reasons,
    }


def maps_check_no_fly_zone(arguments: dict[str, Any]) -> dict[str, Any]:
    """Use AMap nearby search to flag possible airport/military/government POI risks."""

    location = str(arguments.get("location") or "")
    radius = int(arguments.get("radius") or 3000)
    data = _get_json(
        "/v3/place/around",
        {
            "location": location,
            "radius": radius,
            "keywords": "机场|军事|军区|雷达站|政府机关",
            "offset": 20,
            "page": 1,
        },
    )
    if data.get("status") != "1":
        return {"status": "failed", "error": data.get("info") or data.get("infocode") or data.get("error"), "offline": data.get("offline", False)}
    risky_pois = []
    for poi in data.get("pois", []):
        name = poi.get("name", "")
        poi_type = poi.get("type", "")
        if any(word in name for word in ["机场", "军", "雷达", "禁飞"]) or any(word in poi_type for word in ["机场", "军事", "政府"]):
            risky_pois.append(
                {
                    "name": name,
                    "type": poi_type,
                    "distance": poi.get("distance"),
                    "location": poi.get("location"),
                    "address": poi.get("address"),
                }
            )
    return {
        "status": "ok",
        "location": location,
        "radius": radius,
        "is_no_fly_risk": bool(risky_pois),
        "risk_count": len(risky_pois),
        "risky_pois": risky_pois[:5],
        "suggestion": "命中禁飞风险，请勿起飞" if risky_pois else "未命中明显禁飞风险，可继续人工确认",
    }


AMAP_TOOL_HANDLERS = {
    "maps.regeocode": maps_regeocode,
    "maps.geo": maps_geo,
    "maps.weather": maps_weather,
    "safety.weather_flyability": weather_flyability,
    "safety.maps_check_no_fly_zone": maps_check_no_fly_zone,
}