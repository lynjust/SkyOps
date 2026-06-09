# -*- coding: utf-8 -*-
"""One-command benchmark accuracy runner.

Default mode is deterministic and disables LLM calls. Pass ``--use-llm`` when
you want prompt/model accuracy with optional sharding and concurrency.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
import time
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

from agent_dataset_eval import DATA_DIR, eval_evaluators, eval_nlu, eval_plan_first, eval_routes, eval_safety, eval_tool_chains, eval_tool_filter  # noqa: E402


def _disable_llm() -> None:
    os.environ["SKYOPS_DISABLE_AGENTIC_LLM"] = "true"
    os.environ["SKYOPS_DISABLE_ROUTER_LLM"] = "true"
    os.environ["SKYOPS_DISABLE_ARBITRATION_LLM"] = "true"
    os.environ["SKYOPS_DISABLE_NLU_LLM"] = "true"
    os.environ["SKYOPS_DISABLE_NLG_LLM"] = "true"
    os.environ["SKYOPS_ENABLE_LLM_INTENT_RECALL"] = "false"


def _compact(results: dict[str, Any]) -> dict[str, Any]:
    compact: dict[str, Any] = {}
    for name, payload in results.items():
        compact[name] = {key: value for key, value in payload.items() if key != "misses"}
    if "route" in compact or "nlu" in compact:
        compact["headline"] = {
            "route_acc": compact.get("route", {}).get("route_acc"),
            "nlu_intent_acc": compact.get("nlu", {}).get("intent_acc"),
            "nlu_slot_subset_acc": compact.get("nlu", {}).get("slot_subset_acc"),
            "tool_chain_pass_rate": compact.get("tool_chain", {}).get("tool_chain_pass_rate"),
            "tool_filter_pass_rate": compact.get("tool_filter", {}).get("tool_filter_pass_rate"),
            "evaluator_pass_rate": compact.get("evaluator", {}).get("evaluator_pass_rate"),
            "plan_first_pass_rate": compact.get("plan_first", {}).get("plan_first_pass_rate"),
            "safety_pass_rate": compact.get("safety", {}).get("safety_pass_rate"),
        }
    return compact


async def main_async() -> int:
    parser = argparse.ArgumentParser(description="Run SkyOps benchmark datasets and print accuracy metrics.")
    parser.add_argument("--suite", choices=["route", "nlu", "tool-chain", "tool-filter", "evaluator", "plan-first", "safety", "all"], default="all")
    parser.add_argument("--data-dir", type=Path, default=DATA_DIR)
    parser.add_argument("--use-llm", action="store_true", help="Enable configured LLM calls. Default is deterministic local evaluation.")
    parser.add_argument("--use-llm-recall", action="store_true", help="Enable small-model intent tool recall before NLU function calling.")
    parser.add_argument("--shard-count", type=int, default=1, help="Use 5 to run one fifth of route/NLU cases.")
    parser.add_argument("--shard-index", type=int, default=0, help="Zero-based shard index used with --shard-count.")
    parser.add_argument("--concurrency", type=int, default=1, help="Parallel LLM calls for async evaluation suites.")
    parser.add_argument("--case-timeout-sec", type=float, default=180.0, help="Per chat case timeout for tool-chain and safety suites.")
    parser.add_argument("--show-errors", action="store_true")
    parser.add_argument("--output", type=Path, help="Optional JSON report path.")
    args = parser.parse_args()

    if not args.use_llm:
        _disable_llm()
    elif args.use_llm_recall:
        os.environ["SKYOPS_ENABLE_LLM_INTENT_RECALL"] = "true"

    started = time.time()
    results: dict[str, Any] = {}

    def persist_partial() -> None:
        """Write completed suite results so long LLM runs survive outer timeouts."""

        if not args.output:
            return
        partial = dict(results) if args.show_errors else _compact(results)
        partial["_partial"] = True
        partial["elapsed_sec"] = round(time.time() - started, 2)
        partial["llm_enabled"] = bool(args.use_llm)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(partial, ensure_ascii=False, indent=2, default=str), encoding="utf-8")

    if args.suite in {"route", "all"}:
        results["route"] = await eval_routes(args.data_dir / "route_eval.tsv", args.show_errors, args.shard_count, args.shard_index, args.concurrency)
        persist_partial()
    if args.suite in {"nlu", "all"}:
        results["nlu"] = await eval_nlu(args.data_dir / "nlu_intent_eval.tsv", args.show_errors, args.shard_count, args.shard_index, args.concurrency)
        persist_partial()
    if args.suite in {"tool-chain", "all"}:
        results["tool_chain"] = await eval_tool_chains(
            args.data_dir / "tool_chain_eval.jsonl",
            args.show_errors,
            args.concurrency,
            args.case_timeout_sec,
            args.shard_count,
            args.shard_index,
        )
        persist_partial()
    if args.suite in {"tool-filter", "all"}:
        results["tool_filter"] = eval_tool_filter(args.data_dir / "tool_filter_eval.jsonl", args.show_errors)
        persist_partial()
    if args.suite in {"evaluator", "all"}:
        results["evaluator"] = eval_evaluators(args.data_dir / "evaluator_eval.jsonl", args.show_errors)
        persist_partial()
    if args.suite in {"plan-first", "all"}:
        results["plan_first"] = await eval_plan_first(args.data_dir / "plan_first_eval.jsonl", args.show_errors)
        persist_partial()
    if args.suite in {"safety", "all"}:
        results["safety"] = await eval_safety(
            args.data_dir / "safety_reject_eval.tsv",
            args.show_errors,
            args.concurrency,
            args.case_timeout_sec,
            args.shard_count,
            args.shard_index,
        )
        persist_partial()

    payload = _compact(results)
    payload["elapsed_sec"] = round(time.time() - started, 2)
    payload["llm_enabled"] = bool(args.use_llm)
    payload["_partial"] = False
    print(json.dumps(payload, ensure_ascii=False, indent=2, default=str))
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        saved = results if args.show_errors else payload
        if isinstance(saved, dict):
            saved["_partial"] = False
            saved["elapsed_sec"] = payload["elapsed_sec"]
            saved["llm_enabled"] = payload["llm_enabled"]
        args.output.write_text(json.dumps(saved, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    return 0


def main() -> int:
    return asyncio.run(main_async())


if __name__ == "__main__":
    raise SystemExit(main())
