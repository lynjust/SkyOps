"""Rule-based slot extraction fallback for intent tool selection."""

from __future__ import annotations

import re


def extract_slots_from_query(func_name: str, query: str) -> dict[str, str]:
    """Extract simple Chinese slots without depending on the LLM response."""

    slots: dict[str, str] = {}
    distance_match = re.search(r"(\d+(?:\.\d+)?)\s*(米|m|M)", query)
    angle_match = re.search(r"(\d+(?:\.\d+)?)\s*(度|°)", query)
    duration_match = re.search(r"(\d+(?:\.\d+)?)\s*(秒|分钟|min|s)", query)
    if func_name in {"Drone_Ascend", "Drone_Descend", "Mission_Set_Route"}:
        if match := distance_match:
            key = "altitude" if func_name == "Mission_Set_Route" else "height"
            slots[key] = f"{match.group(1)}米"
    if func_name in {"Drone_Takeoff", "Drone_Land", "Drone_Return_Home"}:
        reason_patterns = [
            r"(?:准备起飞|起飞|飞起来)(.+)",
            r"(.+?)(?:后|之后)?降落",
            r"降落(?:到|等待)?(.+)",
            r"(.+?)(?:申请)?返航",
        ]
        for pattern in reason_patterns:
            if match := re.search(pattern, query):
                reason = match.group(1).strip(" ，,。")
                if reason and reason not in {"马上", "立即", "现在", "申请"}:
                    slots["reason"] = reason
                    break
    if func_name == "Drone_Hover" and duration_match:
        slots["duration"] = f"{duration_match.group(1)}{duration_match.group(2)}"
    if func_name == "Drone_Move":
        direction_aliases = [
            ("向前", "向前"),
            ("前进", "前"),
            ("前飞", "前"),
            ("向后", "向后"),
            ("后退", "后"),
            ("后飞", "后"),
            ("向左", "向左"),
            ("左移", "左"),
            ("左飞", "左"),
            ("向右", "向右"),
            ("右移", "右"),
            ("右飞", "右"),
        ]
        for keyword, value in direction_aliases:
            if keyword in query:
                slots["direction"] = value
                break
        if "direction" not in slots:
            for direction in ["前", "后", "左", "右"]:
                if direction in query:
                    slots["direction"] = direction
                    break
        if distance_match:
            slots["distance"] = f"{distance_match.group(1)}米"
    if func_name == "Drone_Turn":
        for direction in ["左", "右"]:
            if direction in query:
                slots["direction"] = direction
                break
        if angle_match:
            slots["angle"] = f"{angle_match.group(1)}度"
    if func_name == "Mission_Set_Route":
        if "光伏" in query:
            slots["mission_type"] = "光伏巡检"
        if "A区" in query:
            slots["site"] = "A区"
    if func_name == "Environment_Query_Weather":
        if "上海" in query:
            slots["location"] = "上海"
        for keyword in ["今天", "明天", "后天"]:
            if keyword in query:
                slots["time"] = keyword
                break
    return slots
