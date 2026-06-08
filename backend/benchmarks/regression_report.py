# -*- coding: utf-8 -*-
"""Run local regression checks and write machine-readable metrics."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def parse_metric_lines(output: str) -> dict[str, float | int]:
    metrics: dict[str, float | int] = {}
    for line in output.splitlines():
        if ":" not in line:
            continue
        key, value = line.split(":", 1)
        key = key.strip()
        raw = value.strip().rstrip("s")
        try:
            numeric = float(raw)
        except ValueError:
            continue
        metrics[key] = int(numeric) if numeric.is_integer() else numeric
    return metrics


def parse_json_metrics(output: str) -> dict[str, object]:
    try:
        payload = json.loads(output)
    except json.JSONDecodeError:
        return {}
    if not isinstance(payload, dict):
        return {}
    headline = payload.get("headline")
    return headline if isinstance(headline, dict) else payload


def run_script(script: str, args: list[str]) -> dict[str, object]:
    started = time.time()
    env = os.environ.copy()
    env.setdefault("SKYOPS_DISABLE_ROUTER_LLM", "true")
    env.setdefault("SKYOPS_DISABLE_ARBITRATION_LLM", "true")
    proc = subprocess.run(
        [sys.executable, str(ROOT / "benchmarks" / script), *args],
        cwd=ROOT,
        text=True,
        capture_output=True,
        env=env,
        check=False,
    )
    return {
        "script": script,
        "ok": proc.returncode == 0,
        "returncode": proc.returncode,
        "elapsed_sec": round(time.time() - started, 3),
        "metrics": parse_json_metrics(proc.stdout) or parse_metric_lines(proc.stdout),
        "stdout": proc.stdout.strip(),
        "stderr": proc.stderr.strip(),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Run SkyOps regression metrics.")
    parser.add_argument("--out", type=Path, default=ROOT / "benchmarks" / "reports" / "regression_metrics.json")
    parser.add_argument("--include-http", action="store_true", help="Also run HTTP-only evaluators that require running services.")
    parser.add_argument("--nlu-url", default="http://127.0.0.1:8009/chatnlu-server/v1")
    parser.add_argument("--reject-url", default="http://127.0.0.1:8000/api/commands/ingest")
    args = parser.parse_args()

    results = [run_script("accuracy_eval.py", ["--suite", "all"])]
    if args.include_http:
        results.append(run_script("nlu_accuracy_eval.py", ["--url", args.nlu_url]))
        results.append(run_script("command_reject_eval.py", ["--url", args.reject_url]))

    report = {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "llm_disabled_for_local_router": True,
        "results": results,
        "summary": {
            "all_ok": all(result["ok"] for result in results),
            "scripts": len(results),
            "total_elapsed_sec": round(sum(float(result["elapsed_sec"]) for result in results), 3),
        },
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report["summary"], ensure_ascii=False))
    return 0 if report["summary"]["all_ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
