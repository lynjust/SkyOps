"""
SkyOps detailed comment: Supports YAML scenario replay for deterministic MVP validation. 
The code is kept small so safety workflows can be tested without real drones or simulators.
"""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

from app.scenario.loader import load_scenario
from app.scenario.telemetry_replay import replay_telemetry


async def run(path: str | Path) -> dict:
    scenario = load_scenario(path)
    results = await replay_telemetry(scenario)
    final = results[-1] if results else {}
    return {"scenario_id": scenario["scenario_id"], "description": scenario.get("description"), "events": results, "final": final, "expected": scenario.get("expected", {})}


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit("Usage: python -m app.scenario.runner <scenario.yaml>")
    result = asyncio.run(run(sys.argv[1]))
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
