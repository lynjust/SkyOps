# -*- coding: utf-8 -*-
"""
Locust benchmark for SkyOps `/api/agent/chat` orchestration.

Run:
    locust -f benchmarks/locust_agent_chat_benchmark.py --host http://127.0.0.1:8000 --headless -u 20 -r 5 -t 60s

中文说明：压测 Dashboard Agent Copilot 主入口，覆盖 AgentRouter + 专业 Agent + MCPGateway。
"""

from __future__ import annotations

import random
import uuid
from pathlib import Path

from locust import HttpUser, between, task

DATA_PATH = Path(__file__).parent / "data" / "route_eval.tsv"
SAMPLES = [line.split("\t")[0] for line in DATA_PATH.read_text(encoding="utf-8").splitlines() if line.strip()]


class AgentChatUser(HttpUser):
    wait_time = between(1, 2)

    @task
    def post_agent_chat(self) -> None:
        self.client.post(
            "/api/agent/chat",
            json={"user_id": "bench_operator", "message": random.choice(SAMPLES), "context": {"trace_id": f"bench-{uuid.uuid4().hex}"}},
            headers={"Content-Type": "application/json"},
            name="POST /api/agent/chat",
        )
