"""
SkyOps detailed comment: Supports YAML scenario replay for deterministic MVP validation. 
The code is kept small so safety workflows can be tested without real drones or simulators.
"""

from __future__ import annotations

from app.agents.flight_monitor_copilot import FlightMonitorCopilot


async def replay_telemetry(scenario: dict) -> list[dict]:
    copilot = FlightMonitorCopilot()
    results: list[dict] = []
    mission = scenario.get("mission", {})
    for event in scenario.get("telemetry_events", []):
        results.append(await copilot.run({**mission, **event, "flight_id": scenario.get("scenario_id", "flight_001")}))
    return results
