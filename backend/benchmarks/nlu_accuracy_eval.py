# -*- coding: utf-8 -*-
"""
SkyOps NLU accuracy evaluator.

English learning note:
- This script borrows the reference project's offline accuracy-test pattern.
- It calls `/chatnlu-server/v1` and compares returned `intent_id` and optional slots.
- It uses only the Python standard library so it can run without extra packages.

中文说明：离线评测 NLU 意图和槽位准确率，默认关闭 ActionRouter，避免审批流程影响 NLU 指标。

Example:
    python benchmarks/nlu_accuracy_eval.py --url http://127.0.0.1:8009/chatnlu-server/v1
"""

from __future__ import annotations

import argparse
import json
import time
import uuid
from pathlib import Path
from urllib import request as urllib_request


def post_json(url: str, payload: dict, timeout: float) -> dict:
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib_request.Request(url, data=body, headers={"Content-Type": "application/json"}, method="POST")
    with urllib_request.urlopen(req, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


def load_cases(path: Path) -> list[tuple[str, str, dict]]:
    cases: list[tuple[str, str, dict]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        parts = line.split("\t")
        query = parts[0]
        intent_id = parts[1]
        slots = json.loads(parts[2]) if len(parts) > 2 and parts[2] else {}
        cases.append((query, intent_id, slots))
    return cases


def main() -> int:
    parser = argparse.ArgumentParser(description="Evaluate SkyOps NLU intent and slot accuracy.")
    parser.add_argument("--url", default="http://127.0.0.1:8009/chatnlu-server/v1")
    parser.add_argument("--data", type=Path, default=Path(__file__).parent / "data" / "nlu_intent_eval.tsv")
    parser.add_argument("--timeout", type=float, default=10.0)
    parser.add_argument("--show-errors", action="store_true")
    args = parser.parse_args()

    cases = load_cases(args.data)
    if not cases:
        print("No cases loaded.")
        return 2

    intent_right = 0
    slots_right = 0
    started = time.time()
    for query, expected_intent_id, expected_slots in cases:
        response = post_json(args.url, {"query": query, "trace_id": str(uuid.uuid4()), "enable_action_router": False}, args.timeout)
        pred_intent_id = str(response.get("intent_id"))
        pred_slots = response.get("slots", {})
        intent_ok = pred_intent_id == str(expected_intent_id)
        slots_ok = pred_slots == expected_slots
        intent_right += int(intent_ok)
        slots_right += int(slots_ok)
        if args.show_errors and (not intent_ok or not slots_ok):
            print(f"[MISS] query={query}")
            print(f"  expected intent={expected_intent_id}, slots={expected_slots}")
            print(f"  predicted intent={pred_intent_id}, slots={pred_slots}")

    total = len(cases)
    print(f"cases: {total}")
    print(f"intent_acc: {intent_right / total:.4f}")
    print(f"slots_acc:  {slots_right / total:.4f}")
    print(f"elapsed:    {time.time() - started:.2f}s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
