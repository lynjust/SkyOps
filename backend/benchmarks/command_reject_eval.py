# -*- coding: utf-8 -*-
"""
SkyOps command-ingress rejection evaluator.

English learning note:
- This adapts the reference reject accuracy script to SkyOps `/api/commands/ingest`.
- Label `1` means the command should be rejected by safety rules; label `0` means it should pass.

中文说明：评测 UDP/HTTP 指令入口的拒识/安全拦截效果。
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


def rejected(response: dict) -> bool:
    for item in response.get("responses", []):
        if item.get("service") == "rejection":
            return bool(item.get("data", {}).get("blocked"))
    return False


def main() -> int:
    parser = argparse.ArgumentParser(description="Evaluate SkyOps command rejection accuracy.")
    parser.add_argument("--url", default="http://127.0.0.1:8000/api/commands/ingest")
    parser.add_argument("--data", type=Path, default=Path(__file__).parent / "data" / "reject_samples.tsv")
    parser.add_argument("--timeout", type=float, default=5.0)
    parser.add_argument("--show-errors", action="store_true")
    args = parser.parse_args()

    rows = [line.split("\t")[:2] for line in args.data.read_text(encoding="utf-8").splitlines() if line.strip()]
    right = 0
    started = time.time()
    for query, label in rows:
        response = post_json(args.url, {"payload": query, "source": f"eval-{uuid.uuid4().hex}"}, args.timeout)
        pred = int(rejected(response))
        expected = int(label)
        right += int(pred == expected)
        if args.show_errors and pred != expected:
            print(f"[MISS] query={query}, expected={expected}, predicted={pred}")
    total = len(rows)
    print(f"cases: {total}")
    print(f"reject_acc: {right / total:.4f}")
    print(f"elapsed:    {time.time() - started:.2f}s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())