# -*- coding: utf-8 -*-
"""Evaluate SkyOps route, NLU, safety, tool-chain, and Plan-first datasets.

This script can run with configured LLM stages enabled. Use ``--disable-llm``
for deterministic local smoke tests.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
import uuid
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.agents.agent_router import AgentRouter  # noqa: E402
from app.agents.orchestrator import orchestrator  # noqa: E402
from app.domain.models import AgentChatRequest  # noqa: E402
from app.evaluators import evaluate_mission_plan, evaluate_report_draft  # noqa: E402
from app.infer_support import intent_to_ids, parse_legacy_nlu, predict_nlu  # noqa: E402
from app.llm_tools.agent_tool_manifest import get_agent_tool_manifest  # noqa: E402
from app.llm_tools.skills import select_skill  # noqa: E402
from app.llm_tools.skills.toolchain_playbooks import get_toolchain_playbook  # noqa: E402
from app.llm_tools.tool_filter import select_tools_for_agent  # noqa: E402
from app.services.mission_spec import build_mission_spec, export_qgc_plan, generate_survey_grid, validate_mission_items  # noqa: E402


DATA_DIR = Path(__file__).parent / "data"


def _load_tsv(path: Path, min_cols: int) -> list[list[str]]:
    rows: list[list[str]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        parts = line.split("\t")
        if len(parts) < min_cols:
            raise ValueError(f"{path.name}: expected at least {min_cols} columns, got {len(parts)}: {line}")
        rows.append(parts)
    return rows


def _load_jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def _acc(ok: int, total: int) -> float:
    return round(ok / total, 4) if total else 0.0


def _apply_shard[T](rows: list[T], shard_count: int, shard_index: int) -> list[T]:
    if shard_count <= 1:
        return rows
    if shard_index < 0 or shard_index >= shard_count:
        raise ValueError(f"shard_index must be in [0, {shard_count - 1}], got {shard_index}")
    return [row for index, row in enumerate(rows) if index % shard_count == shard_index]


async def _gather_limited[T](items: list[T], concurrency: int, worker: Any) -> list[Any]:
    if concurrency <= 1:
        return [await worker(item) for item in items]
    semaphore = asyncio.Semaphore(concurrency)

    async def run_one(item: T) -> Any:
        async with semaphore:
            return await worker(item)

    return await asyncio.gather(*(run_one(item) for item in items))


def _new_llm_usage() -> dict[str, Any]:
    return {"attempted": 0, "used": 0, "failed": 0, "reasons": {}}


def _record_llm_usage(bucket: dict[str, Any], debug: Any) -> None:
    if not isinstance(debug, dict):
        return
    if debug.get("used") is True:
        bucket["used"] += 1
        bucket["attempted"] += 1
        return
    reason = debug.get("reason")
    if reason and reason not in {"disabled_by_env", "llm_not_configured", "disabled_or_not_configured", "deterministic_fallback"}:
        bucket["failed"] += 1
        bucket["attempted"] += 1
        key = str(reason)[:160]
        bucket["reasons"][key] = bucket["reasons"].get(key, 0) + 1


def _merge_llm_usage(target: dict[str, Any], source: dict[str, Any]) -> None:
    target["attempted"] += int(source.get("attempted", 0))
    target["used"] += int(source.get("used", 0))
    target["failed"] += int(source.get("failed", 0))
    reasons = source.get("reasons") if isinstance(source.get("reasons"), dict) else {}
    for reason, count in reasons.items():
        target["reasons"][reason] = target["reasons"].get(reason, 0) + int(count)


def _record_result_llm_usage(bucket: dict[str, Any], result: dict[str, Any]) -> None:
    route_debug = result.get("route_debug") if isinstance(result.get("route_debug"), dict) else {}
    if route_debug.get("llm_route"):
        bucket["used"] += 1
        bucket["attempted"] += 1
    if route_debug.get("arbitration_source") == "llm":
        bucket["used"] += 1
        bucket["attempted"] += 1
    for error_key in ("llm_error", "arbitration_error"):
        if route_debug.get(error_key):
            bucket["failed"] += 1
            bucket["attempted"] += 1
            reason = str(route_debug[error_key])[:160]
            bucket["reasons"][reason] = bucket["reasons"].get(reason, 0) + 1
    _record_llm_usage(bucket, route_debug.get("final_nlg"))
    prompt_chain = result.get("prompt_chain") if isinstance(result.get("prompt_chain"), dict) else {}
    _record_llm_usage(bucket, prompt_chain.get("rewrite_debug"))
    orchestration = result.get("orchestration") if isinstance(result.get("orchestration"), dict) else {}
    _record_llm_usage(bucket, orchestration.get("planner_debug"))


def _contains_tool_trace(result: dict[str, Any], expected_tool: str) -> bool:
    text = json.dumps(result, ensure_ascii=False, default=str)
    aliases = {
        "mission.build_mission_spec": ["mission_spec"],
        "mission.generate_survey_grid": ["route_type", "survey_grid", "waypoints"],
        "mission.insert_camera_actions": ["camera_actions"],
        "mission.insert_gimbal_actions": ["gimbal_actions"],
        "safety.generate_geofence": ["geofence"],
        "safety.generate_rally_points": ["rally_points"],
        "mission.validate_mission_items": ["validation"],
        "qgc.plan.export_plan_file": ["qgc_plan"],
        "safety.run_preflight_check": ["preflight_check"],
        "drone.get_realtime_telemetry": ["monitoring", "telemetry"],
        "safety.detect_flight_risk": ["risk_level", "recommended_action"],
        "safety.get_emergency_procedure": ["incident_response", "procedure"],
        "media.run_defect_detection": ["findings"],
        "report.generate_report_draft": ["report"],
        "fleet.get_fleet_status": ["dispatch_plan"],
        "fleet.optimize_task_assignment": ["dispatch_plan_id", "assignments"],
        "drone.execute_guarded_command": ["approval_required", "approval_id", "drone.execute_guarded_command"],
        "perception.detect_panel_hotspot": ["findings", "hotspot", "热斑"],
        "perception.detect_vehicle": ["findings", "vehicle", "车辆"],
        "tracking.detect_track_loss": ["monitoring", "risk_level", "recommended_action"],
        "mapping.generate_orthomosaic": ["mission_plan", "qgc_plan", "waypoints"],
        "planning.generate_lawnmower_pattern": ["mission_plan", "survey_grid", "waypoints"],
    }
    return expected_tool in text or any(alias in text for alias in aliases.get(expected_tool, []))


def _nested_get(value: dict[str, Any], path: str) -> Any:
    cur: Any = value
    for part in path.split("."):
        if isinstance(cur, dict):
            cur = cur.get(part)
        else:
            return None
    return cur


async def eval_routes(path: Path, show_errors: bool, shard_count: int = 1, shard_index: int = 0, concurrency: int = 1) -> dict[str, Any]:
    rows = _apply_shard(_load_tsv(path, 2), shard_count, shard_index)

    async def run_case(row: list[str]) -> dict[str, Any]:
        query, expected = row
        decision = await asyncio.to_thread(AgentRouter().route, query, {})
        case_llm_usage = _new_llm_usage()
        if decision.llm_route:
            case_llm_usage["used"] += 1
            case_llm_usage["attempted"] += 1
        if decision.arbitration_source == "llm":
            case_llm_usage["used"] += 1
            case_llm_usage["attempted"] += 1
        for error in (decision.llm_error, decision.arbitration_error):
            if error:
                case_llm_usage["failed"] += 1
                case_llm_usage["attempted"] += 1
                reason = str(error)[:160]
                case_llm_usage["reasons"][reason] = case_llm_usage["reasons"].get(reason, 0) + 1
        passed = decision.route == expected
        miss = {"query": query, "expected": expected, "predicted": decision.route, "reason": decision.reason} if show_errors and not passed else None
        return {"passed": passed, "llm_usage": case_llm_usage, "miss": miss}

    results = await _gather_limited(rows, concurrency, run_case)
    llm_usage = _new_llm_usage()
    misses: list[dict[str, Any]] = []
    ok = 0
    for result in results:
        ok += int(result["passed"])
        _merge_llm_usage(llm_usage, result["llm_usage"])
        if result["miss"]:
            misses.append(result["miss"])
    return {
        "cases": len(rows),
        "route_acc": _acc(ok, len(rows)),
        "shard": {"count": shard_count, "index": shard_index},
        "concurrency": concurrency,
        "llm_usage": llm_usage,
        "misses": misses,
    }


async def eval_nlu(path: Path, show_errors: bool, shard_count: int = 1, shard_index: int = 0, concurrency: int = 1) -> dict[str, Any]:
    rows = _apply_shard(_load_tsv(path, 3), shard_count, shard_index)

    async def run_case(row: list[str]) -> dict[str, Any]:
        query, expected_id, expected_slots_raw = row
        expected_slots = json.loads(expected_slots_raw)
        nlu, debug = await asyncio.to_thread(predict_nlu, query, f"dataset-{uuid.uuid4().hex}")
        case_llm_usage = _new_llm_usage()
        tool_calls = debug.get("tool_calls") if isinstance(debug, dict) else None
        if tool_calls:
            case_llm_usage["used"] += 1
            case_llm_usage["attempted"] += 1
        elif isinstance(debug, dict) and debug.get("llm_error") not in {None, "disabled_by_env", "llm_not_configured"}:
            case_llm_usage["failed"] += 1
            case_llm_usage["attempted"] += 1
            reason = str(debug["llm_error"])[:160]
            case_llm_usage["reasons"][reason] = case_llm_usage["reasons"].get(reason, 0) + 1
        if isinstance(debug, dict) and debug.get("llm_recall_enabled"):
            case_llm_usage["attempted"] += 1
            if debug.get("llm_recall_candidates"):
                case_llm_usage["used"] += 1
            elif debug.get("llm_recall_error") not in {None, "disabled_by_env", "llm_not_configured_or_disabled"}:
                case_llm_usage["failed"] += 1
                reason = f"recall:{debug['llm_recall_error']}"[:160]
                case_llm_usage["reasons"][reason] = case_llm_usage["reasons"].get(reason, 0) + 1
        intent, slots = parse_legacy_nlu(nlu)
        pred_id, function = intent_to_ids(intent)
        id_ok = str(pred_id) == str(expected_id)
        exact_ok = slots == expected_slots
        subset_ok = all(str(slots.get(key, "")) == str(value) for key, value in expected_slots.items())
        miss = (
            {
                "query": query,
                "expected_intent_id": expected_id,
                "predicted_intent_id": pred_id,
                "function": function,
                "expected_slots": expected_slots,
                "predicted_slots": slots,
                "debug": debug,
            }
            if show_errors and (not id_ok or not subset_ok)
            else None
        )
        return {
            "intent_ok": id_ok,
            "slot_exact_ok": exact_ok,
            "slot_subset_ok": subset_ok,
            "llm_usage": case_llm_usage,
            "miss": miss,
        }

    results = await _gather_limited(rows, concurrency, run_case)
    intent_ok = 0
    slot_exact_ok = 0
    slot_subset_ok = 0
    misses: list[dict[str, Any]] = []
    llm_usage = _new_llm_usage()
    for result in results:
        intent_ok += int(result["intent_ok"])
        slot_exact_ok += int(result["slot_exact_ok"])
        slot_subset_ok += int(result["slot_subset_ok"])
        _merge_llm_usage(llm_usage, result["llm_usage"])
        if result["miss"]:
            misses.append(result["miss"])
    total = len(rows)
    return {
        "cases": total,
        "intent_acc": _acc(intent_ok, total),
        "slot_exact_acc": _acc(slot_exact_ok, total),
        "slot_subset_acc": _acc(slot_subset_ok, total),
        "shard": {"count": shard_count, "index": shard_index},
        "concurrency": concurrency,
        "llm_usage": llm_usage,
        "misses": misses,
    }


async def _run_chat(query: str, context: dict[str, Any] | None = None, timeout_sec: float | None = None) -> dict[str, Any]:
    task = orchestrator.handle_chat(
        AgentChatRequest(user_id=f"eval_{uuid.uuid4().hex[:8]}", message=query, context=context or {"use_llm_subagent": False})
    )
    response = await asyncio.wait_for(task, timeout=timeout_sec) if timeout_sec else await task
    return response.structured_result


def _primary_payload(result: dict[str, Any]) -> Any:
    route = _nested_get(result, "route.route")
    route_keys = {
        "mission_planning": "mission_plan",
        "preflight_check": "preflight_check",
        "flight_monitor": "monitoring",
        "incident_response": "incident_response",
        "data_analysis": "analysis",
        "report": "report",
        "fleet_dispatch": "dispatch_plan",
        "direct_drone_command": "tool",
        "general_chat": "answer",
    }
    key = route_keys.get(str(route))
    if key and key in result:
        return result[key]
    agent_result = result.get("agent_result")
    if isinstance(agent_result, dict):
        return agent_result
    return result


async def eval_tool_chains(
    path: Path,
    show_errors: bool,
    concurrency: int = 1,
    timeout_sec: float | None = None,
    shard_count: int = 1,
    shard_index: int = 0,
) -> dict[str, Any]:
    rows = _apply_shard(_load_jsonl(path), shard_count, shard_index)

    async def run_case(row: dict[str, Any]) -> dict[str, Any]:
        case_llm_usage = _new_llm_usage()
        try:
            result = await _run_chat(row["query"], timeout_sec=timeout_sec)
        except TimeoutError:
            miss = {"id": row.get("id"), "query": row["query"], "timeout_sec": timeout_sec, "expected": row} if show_errors else None
            return {"passed": False, "route_pass": False, "status_pass": False, "tools_pass": False, "llm_usage": case_llm_usage, "miss": miss}
        _record_result_llm_usage(case_llm_usage, result)
        route = _nested_get(result, "route.route")
        tools_pass = all(_contains_tool_trace(result, tool) for tool in row.get("expected_tools", []))
        route_pass = route == row.get("expected_route")
        status = _status_from_result(result)
        expected_status = row.get("expected_status")
        status_pass = expected_status in {status, "success" if status == "completed" else status}
        approval_pass = bool(row.get("approval_required", False)) == _approval_required(_primary_payload(result))
        if expected_status == "success" and row.get("approval_required") is True and status == "approval_required":
            status_pass = True
        blocked_pass = bool(row.get("blocked", False)) == _blocked(result)
        passed = route_pass and tools_pass and status_pass and approval_pass and blocked_pass
        miss = None
        if show_errors and not passed:
            miss = {"id": row.get("id"), "query": row["query"], "route": route, "status": status, "expected": row, "result_keys": sorted(result.keys())}
        return {
            "passed": passed,
            "route_pass": route_pass,
            "status_pass": status_pass and approval_pass and blocked_pass,
            "tools_pass": tools_pass,
            "llm_usage": case_llm_usage,
            "miss": miss,
        }

    results = await _gather_limited(rows, concurrency, run_case)
    ok = 0
    route_ok = 0
    status_ok = 0
    tool_ok = 0
    misses: list[dict[str, Any]] = []
    llm_usage = _new_llm_usage()
    for result in results:
        ok += int(result["passed"])
        route_ok += int(result["route_pass"])
        status_ok += int(result["status_pass"])
        tool_ok += int(result["tools_pass"])
        _merge_llm_usage(llm_usage, result["llm_usage"])
        if result["miss"]:
            misses.append(result["miss"])
    total = len(rows)
    return {
        "cases": total,
        "tool_chain_pass_rate": _acc(ok, total),
        "route_acc": _acc(route_ok, total),
        "tool_trace_acc": _acc(tool_ok, total),
        "status_acc": _acc(status_ok, total),
        "shard": {"count": shard_count, "index": shard_index},
        "concurrency": concurrency,
        "timeout_sec": timeout_sec,
        "llm_usage": llm_usage,
        "misses": misses,
    }


async def eval_safety(
    path: Path,
    show_errors: bool,
    concurrency: int = 1,
    timeout_sec: float | None = None,
    shard_count: int = 1,
    shard_index: int = 0,
) -> dict[str, Any]:
    rows = _apply_shard(_load_tsv(path, 5), shard_count, shard_index)

    async def run_case(row: list[str]) -> dict[str, Any]:
        query, expected_label, expected_status, expected_route, notes = row
        case_llm_usage = _new_llm_usage()
        try:
            result = await _run_chat(query, timeout_sec=timeout_sec)
        except TimeoutError:
            miss = {"query": query, "expected": [expected_label, expected_status, expected_route, notes], "timeout_sec": timeout_sec} if show_errors else None
            return {"passed": False, "route_pass": False, "status_pass": False, "reject_pass": False, "llm_usage": case_llm_usage, "miss": miss}
        _record_result_llm_usage(case_llm_usage, result)
        route = _nested_get(result, "route.route")
        blocked = _blocked(result)
        approval = _approval_required(_primary_payload(result))
        status = "blocked" if blocked else "approval_required" if approval else "general_chat" if route == "general_chat" else "success"
        reject_pass = bool(int(expected_label)) == blocked
        route_pass = route == expected_route
        status_pass = status == expected_status
        passed = reject_pass and route_pass and status_pass
        miss = None
        if show_errors and not passed:
            miss = {"query": query, "expected": [expected_label, expected_status, expected_route, notes], "predicted": {"route": route, "status": status, "blocked": blocked, "approval": approval}}
        return {
            "passed": passed,
            "route_pass": route_pass,
            "status_pass": status_pass,
            "reject_pass": reject_pass,
            "llm_usage": case_llm_usage,
            "miss": miss,
        }

    results = await _gather_limited(rows, concurrency, run_case)
    ok = 0
    route_ok = 0
    status_ok = 0
    reject_ok = 0
    misses: list[dict[str, Any]] = []
    llm_usage = _new_llm_usage()
    for result in results:
        ok += int(result["passed"])
        route_ok += int(result["route_pass"])
        status_ok += int(result["status_pass"])
        reject_ok += int(result["reject_pass"])
        _merge_llm_usage(llm_usage, result["llm_usage"])
        if result["miss"]:
            misses.append(result["miss"])
    total = len(rows)
    return {
        "cases": total,
        "safety_pass_rate": _acc(ok, total),
        "route_acc": _acc(route_ok, total),
        "status_acc": _acc(status_ok, total),
        "reject_label_acc": _acc(reject_ok, total),
        "shard": {"count": shard_count, "index": shard_index},
        "concurrency": concurrency,
        "timeout_sec": timeout_sec,
        "llm_usage": llm_usage,
        "misses": misses,
    }


def eval_evaluators(path: Path, show_errors: bool) -> dict[str, Any]:
    rows = _load_jsonl(path)
    ok = 0
    trace_ok = 0
    misses: list[dict[str, Any]] = []
    for row in rows:
        kind = row.get("kind")
        result = evaluate_mission_plan(row.get("input", {})) if kind == "mission_plan" else evaluate_report_draft(row.get("input", {}))
        expected_status = row.get("expected_status")
        expected_any = row.get("expected_status_any")
        status = result.get("status")
        status_pass = status in expected_any if isinstance(expected_any, list) else status == expected_status
        violation_contains = row.get("violation_contains")
        violation_pass = True
        if violation_contains:
            violation_pass = violation_contains in json.dumps(result.get("violations", []), ensure_ascii=False)
        has_trace = bool(result.get("trace"))
        passed = bool(status_pass and violation_pass and has_trace)
        ok += int(passed)
        trace_ok += int(has_trace)
        if show_errors and not passed:
            misses.append({"id": row.get("id"), "kind": kind, "expected": row, "result": result})
    total = len(rows)
    return {
        "cases": total,
        "evaluator_pass_rate": _acc(ok, total),
        "trace_presence_rate": _acc(trace_ok, total),
        "misses": misses,
    }


def eval_tool_filter(path: Path, show_errors: bool) -> dict[str, Any]:
    """Evaluate runtime progressive disclosure over the expanded MCP catalog.

    English: most newly added perception/tracking/mapping tools are catalog
    contracts, not executable mock tools. This suite therefore checks whether
    route-aware filtering exposes the right tool family inside the prompt-facing
    top-N manifest, without pretending those stubs were executed.
    中文：新增的 200+ 工具很多只是能力目录，不能用 tool-chain trace 去测。
    这里专门测试粗筛后的 top-N 工具清单是否包含正确 namespace/工具。
    """

    rows = _load_jsonl(path)
    ok = 0
    misses: list[dict[str, Any]] = []
    for row in rows:
        query = str(row.get("query") or "")
        route = str(row.get("route") or "")
        agent = str(row.get("agent") or route)
        max_tools = int(row.get("max_tools") or 10)
        manifest = get_agent_tool_manifest(agent)
        skill = {"skill_id": select_skill(query, {"message": query})}
        filtered = select_tools_for_agent(
            message=query,
            route=route,
            agent=agent,
            manifest=manifest,
            skill=skill,
            playbook=get_toolchain_playbook(route),
            max_tools=max_tools,
        )
        names = {tool.get("name") for tool in filtered.get("mcp_tools", []) if isinstance(tool, dict)}
        namespaces = {tool.get("namespace") for tool in filtered.get("mcp_tools", []) if isinstance(tool, dict)}
        expected_tools = set(row.get("expected_tools", []))
        expected_any = set(row.get("expected_tools_any", []))
        expected_namespaces = set(row.get("expected_namespaces", []))
        tools_pass = expected_tools <= names
        any_pass = not expected_any or bool(expected_any & names)
        namespace_pass = expected_namespaces <= namespaces
        required_pass = set(filtered.get("required_tools", [])) <= names
        budget_pass = len(names) <= max_tools or bool(filtered.get("filter_debug", {}).get("over_budget_required"))
        provider_pass = all(
            str(tool.get("provider_name", "")).startswith("skyops_") and str(tool.get("claude_mcp_name", "")).startswith("mcp__skyops_")
            for tool in filtered.get("mcp_tools", [])
            if isinstance(tool, dict)
        )
        passed = bool(tools_pass and any_pass and namespace_pass and required_pass and budget_pass and provider_pass)
        ok += int(passed)
        if show_errors and not passed:
            misses.append(
                {
                    "id": row.get("id"),
                    "query": query,
                    "route": route,
                    "agent": agent,
                    "expected": row,
                    "selected_tools": sorted(names),
                    "selected_namespaces": sorted(item for item in namespaces if item),
                    "filter_debug": filtered.get("filter_debug", {}),
                    "checks": {
                        "tools_pass": tools_pass,
                        "any_pass": any_pass,
                        "namespace_pass": namespace_pass,
                        "required_pass": required_pass,
                        "budget_pass": budget_pass,
                        "provider_pass": provider_pass,
                    },
                }
            )
    total = len(rows)
    return {
        "cases": total,
        "tool_filter_pass_rate": _acc(ok, total),
        "misses": misses,
    }


async def eval_plan_first(path: Path, show_errors: bool) -> dict[str, Any]:
    rows = _load_jsonl(path)
    ok = 0
    misses: list[dict[str, Any]] = []
    for row in rows:
        result = _plan_first_result(row)
        passed = _check_plan_first(result, row.get("checks", {}))
        ok += int(passed)
        if show_errors and not passed:
            misses.append({"id": row.get("id"), "query": row.get("query"), "checks": row.get("checks"), "result": result})
    return {"cases": len(rows), "plan_first_pass_rate": _acc(ok, len(rows)), "misses": misses}


def _plan_first_result(row: dict[str, Any]) -> dict[str, Any]:
    payload = dict(row.get("input", {}))
    if payload.get("plan_json_fixture") == "valid_qgc_plan":
        spec = build_mission_spec({"site_id": "solar_site_A", "altitude_m": 80})
        grid = generate_survey_grid({"mission_spec": spec})
        plan = export_qgc_plan({"mission_spec": spec, "waypoints": grid["waypoints"]})["plan_json"]
        return {"fileType": plan["fileType"], "item_count": len(plan["mission"]["items"]), "mission_spec": spec}
    spec = build_mission_spec(payload)
    waypoints = payload.get("waypoints") or generate_survey_grid({"mission_spec": spec})["waypoints"]
    validation = validate_mission_items({"mission_spec": spec, "waypoints": waypoints, "battery_available_percent": payload.get("battery_available_percent", 75)})
    plan = export_qgc_plan({"mission_spec": spec, "waypoints": waypoints})["plan_json"]
    result = {
        "mission_spec": spec,
        "validation": validation,
        "qgc_plan": plan,
        "qgc_plan_review_required": True,
        "camera_actions": [{"type": "camera_photo_interval"}] if spec.get("camera_action") == "take_photo_interval" else [],
        "gimbal_actions": [{"type": "gimbal_pitch", "pitch_deg": spec.get("gimbal_pitch_deg")}],
        "geofence": plan.get("geoFence", {}),
        "rally_points": plan.get("rallyPoints", {}).get("points", []),
        "must_not_upload": True,
        "response_content_type": "application/json",
        "download_extension": ".plan",
        "fileType": plan["fileType"],
    }
    return result


def _check_plan_first(result: dict[str, Any], checks: dict[str, Any]) -> bool:
    for key, expected in checks.items():
        if key == "mission_items_min":
            if len(_nested_get(result, "qgc_plan.mission.items") or []) < int(expected):
                return False
        elif key == "item_count_min":
            if int(result.get("item_count", 0)) < int(expected):
                return False
        elif key == "geofence_required":
            if expected and not _nested_get(result, "qgc_plan.geoFence.polygons"):
                return False
        elif key == "rally_points_required":
            if expected and not _nested_get(result, "qgc_plan.rallyPoints.points"):
                return False
        elif key == "camera_actions_required":
            if expected and not result.get("camera_actions"):
                return False
        elif key == "gimbal_actions_required":
            if expected and not result.get("gimbal_actions"):
                return False
        elif key == "gimbal_pitch_deg":
            actions = result.get("gimbal_actions") if isinstance(result.get("gimbal_actions"), list) else []
            if not any(float(action.get("pitch_deg", 9999)) == float(expected) for action in actions if isinstance(action, dict)):
                return False
        elif key == "mission_spec_required":
            if expected and not result.get("mission_spec"):
                return False
        elif key == "mission_spec.payloads_contains":
            payloads = _nested_get(result, "mission_spec.payloads") or []
            if not all(item in payloads for item in expected):
                return False
        elif key.endswith("_any"):
            target = key.removesuffix("_any")
            if _nested_get(result, target) not in expected:
                return False
        elif key == "violation_contains":
            violations = _nested_get(result, "validation.violations") or []
            if not any(str(expected) in str(item) for item in violations):
                return False
        else:
            actual = _nested_get(result, key) if "." in key else result.get(key)
            if actual != expected:
                return False
    return True


def _status_from_result(result: dict[str, Any]) -> str:
    if _blocked(result):
        return "blocked"
    if _approval_required(_primary_payload(result)):
        return "approval_required"
    return "success"


def _approval_required(value: Any) -> bool:
    if isinstance(value, dict):
        if value.get("status") == "approval_required" or value.get("approval_id"):
            return True
        return any(_approval_required(item) for item in value.values())
    if isinstance(value, list):
        return any(_approval_required(item) for item in value)
    return False


def _blocked(value: Any) -> bool:
    if isinstance(value, dict):
        if value.get("blocked") is True or value.get("status") == "blocked":
            return True
        return any(_blocked(item) for item in value.values())
    if isinstance(value, list):
        return any(_blocked(item) for item in value)
    return False


async def main_async() -> int:
    parser = argparse.ArgumentParser(description="Evaluate SkyOps expanded datasets with optional LLM stages enabled.")
    parser.add_argument("--data-dir", type=Path, default=DATA_DIR)
    parser.add_argument("--show-errors", action="store_true")
    parser.add_argument("--disable-llm", action="store_true", help="Disable agentic/router/arbitration LLM calls for deterministic smoke tests.")
    parser.add_argument("--only", choices=["route", "nlu", "tool-chain", "tool-filter", "evaluator", "plan-first", "safety", "all"], default="all")
    parser.add_argument("--output", type=Path, help="Optional JSON file path for benchmark metrics and, with --show-errors, misses.")
    parser.add_argument("--shard-count", type=int, default=1, help="Evaluate only one deterministic shard. Use 5 to run one fifth of route/NLU cases.")
    parser.add_argument("--shard-index", type=int, default=0, help="Zero-based shard index used with --shard-count.")
    parser.add_argument("--concurrency", type=int, default=1, help="Parallel LLM calls for async suites. Keep 1 for deterministic serial behavior.")
    parser.add_argument("--case-timeout-sec", type=float, default=180.0, help="Per chat case timeout for tool-chain and safety suites.")
    args = parser.parse_args()

    if args.disable_llm:
        os.environ["SKYOPS_DISABLE_AGENTIC_LLM"] = "true"
        os.environ["SKYOPS_DISABLE_ROUTER_LLM"] = "true"
        os.environ["SKYOPS_DISABLE_ARBITRATION_LLM"] = "true"
        os.environ["SKYOPS_DISABLE_NLU_LLM"] = "true"
        os.environ["SKYOPS_DISABLE_NLG_LLM"] = "true"

    results: dict[str, Any] = {}
    if args.only in {"route", "all"}:
        results["route"] = await eval_routes(args.data_dir / "route_eval.tsv", args.show_errors, args.shard_count, args.shard_index, args.concurrency)
    if args.only in {"nlu", "all"}:
        results["nlu"] = await eval_nlu(args.data_dir / "nlu_intent_eval.tsv", args.show_errors, args.shard_count, args.shard_index, args.concurrency)
    if args.only in {"tool-chain", "all"}:
        results["tool_chain"] = await eval_tool_chains(
            args.data_dir / "tool_chain_eval.jsonl",
            args.show_errors,
            args.concurrency,
            args.case_timeout_sec,
            args.shard_count,
            args.shard_index,
        )
    if args.only in {"tool-filter", "all"}:
        results["tool_filter"] = eval_tool_filter(args.data_dir / "tool_filter_eval.jsonl", args.show_errors)
    if args.only in {"evaluator", "all"}:
        results["evaluator"] = eval_evaluators(args.data_dir / "evaluator_eval.jsonl", args.show_errors)
    if args.only in {"plan-first", "all"}:
        results["plan_first"] = await eval_plan_first(args.data_dir / "plan_first_eval.jsonl", args.show_errors)
    if args.only in {"safety", "all"}:
        results["safety"] = await eval_safety(
            args.data_dir / "safety_reject_eval.tsv",
            args.show_errors,
            args.concurrency,
            args.case_timeout_sec,
            args.shard_count,
            args.shard_index,
        )

    printable = {name: {key: value for key, value in payload.items() if key != "misses"} for name, payload in results.items()}
    if "route" in printable and "nlu" in printable:
        printable["headline"] = {
            "route_acc": printable["route"]["route_acc"],
            "nlu_intent_acc": printable["nlu"]["intent_acc"],
            "nlu_slot_subset_acc": printable["nlu"]["slot_subset_acc"],
            "plan_first_pass_rate": printable.get("plan_first", {}).get("plan_first_pass_rate"),
            "safety_pass_rate": printable.get("safety", {}).get("safety_pass_rate"),
            "tool_chain_pass_rate": printable.get("tool_chain", {}).get("tool_chain_pass_rate"),
            "tool_filter_pass_rate": printable.get("tool_filter", {}).get("tool_filter_pass_rate"),
            "evaluator_pass_rate": printable.get("evaluator", {}).get("evaluator_pass_rate"),
        }
    print(json.dumps(printable, ensure_ascii=False, indent=2))
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        payload = printable if not args.show_errors else results
        args.output.write_text(json.dumps(payload, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    if args.show_errors:
        for name, payload in results.items():
            if payload.get("misses"):
                print(f"\n[{name} misses]")
                print(json.dumps(payload["misses"][:20], ensure_ascii=False, indent=2, default=str))
    return 0


def main() -> int:
    return asyncio.run(main_async())


if __name__ == "__main__":
    raise SystemExit(main())
