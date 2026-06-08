# -*- coding: utf-8 -*-
"""
Locust benchmark for SkyOps command-ingress endpoint.

Run:
    locust -f benchmarks/locust_command_ingress_benchmark.py --host http://127.0.0.1:8000 --headless -u 100 -r 20 -t 60s

中文说明：压测外部 HTTP/UDP 指令模拟入口，覆盖 nlu/rejection/intent/chat/dashboard 响应链。
"""

from __future__ import annotations

import random
import uuid
from pathlib import Path

from locust import HttpUser, between, task

DATA_PATH = Path(__file__).parent / "data" / "reject_samples.tsv"
SAMPLES = [line.split("\t")[0] for line in DATA_PATH.read_text(encoding="utf-8").splitlines() if line.strip()]


class CommandIngressUser(HttpUser):
    wait_time = between(0.5, 1.0)

    @task
    def post_command_ingress(self) -> None:
        self.client.post(
            "/api/commands/ingest",
            json={"payload": random.choice(SAMPLES), "source": f"locust-{uuid.uuid4().hex}"},
            headers={"Content-Type": "application/json"},
            name="POST /api/commands/ingest",
        )