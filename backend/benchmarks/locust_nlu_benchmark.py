# -*- coding: utf-8 -*-
"""
Locust benchmark for SkyOps standalone NLU service.

Run:
    locust -f benchmarks/locust_nlu_benchmark.py --host http://127.0.0.1:8009 --headless -u 10 -r 5 -t 60s

中文说明：压测 /chatnlu-server/v1，默认关闭 ActionRouter，只测 NLU 延迟和吞吐。
"""

from __future__ import annotations

import random
import uuid
from pathlib import Path

from locust import HttpUser, between, task

DATA_PATH = Path(__file__).parent / "data" / "nlu_intent_eval.tsv"
SAMPLES = [line.split("\t")[0] for line in DATA_PATH.read_text(encoding="utf-8").splitlines() if line.strip()]


class NLUUser(HttpUser):
    wait_time = between(1, 1.5)

    @task
    def post_nlu(self) -> None:
        self.client.post(
            "/chatnlu-server/v1",
            json={"query": random.choice(SAMPLES), "trace_id": f"skyops-{uuid.uuid4().hex}", "enable_action_router": False},
            headers={"Content-Type": "application/json"},
            name="POST /chatnlu-server/v1",
        )
