"""
Runtime tool coarse filtering for SkyOps agent prompts.

English:
- The full per-agent manifest remains the backend authorization boundary.
- This module builds a small prompt-facing manifest before DAG planning or
  subagent prompting: route -> required playbook tools -> namespace/domain
  coarse filter -> keyword/BM25-like scoring -> permission filter -> top N.
- No embedding model is required in the first version; a semantic reranker can
  be added later behind the same function.

中文：
- 完整工具目录用于后端权限校验，不能为了省 token 直接删掉。
- 这里生成“给 LLM 看的小工具目录”：先保留 playbook 必选工具，再按 namespace
  和关键词粗筛，最后限制到默认 10 个工具。
- 第一版不依赖 embedding，避免引入模型下载、延迟和部署复杂度。
"""

from __future__ import annotations

import math
import os
import re
from collections import Counter
from typing import Any

from app.domain.models import PermissionLevel
from app.llm_tools.agent_tool_manifest import agent_route_for_name
from app.llm_tools.skills.toolchain_playbooks import ToolchainPlaybook, get_toolchain_playbook

DEFAULT_MAX_TOOLS_PER_AGENT = 10
DEFAULT_TOOL_SCORER_CANDIDATES = 50

ROUTE_CATEGORY_HINTS: dict[str, set[str]] = {
    "mission_planning": {"mission", "qgc_plan", "qgc.plan", "planning", "mapping", "maps", "safety", "payload"},
    "preflight_check": {"drone", "vehicle", "payload", "safety", "diagnostics", "maps"},
    "flight_monitor": {"drone", "vehicle", "navigation", "tracking", "safety", "diagnostics", "logs"},
    "incident_response": {"drone", "vehicle", "navigation", "tracking", "safety", "operations", "diagnostics", "logs"},
    "data_analysis": {"media", "perception", "mapping", "payload"},
    "report": {"report", "logs", "operations", "diagnostics", "media", "perception"},
    "fleet_dispatch": {"fleet", "planning", "operations", "drone", "vehicle"},
    "direct_drone_command": {"drone", "mission", "payload", "safety", "vehicle"},
    "general_chat": set(),
}

AGENT_CATEGORY_HINTS: dict[str, set[str]] = {
    "mission_agent": {"mission", "qgc_plan", "qgc.plan", "planning", "mapping", "fleet", "maps", "safety"},
    "safety_agent": {"drone", "vehicle", "safety", "navigation", "tracking", "diagnostics", "logs", "payload"},
    "inspection_agent": {"media", "perception", "mapping", "payload"},
    "report_agent": {"report", "logs", "operations", "diagnostics", "media", "perception"},
    "command_agent": {"drone", "payload", "mission", "safety", "vehicle"},
    "general_agent": set(),
}

ROUTE_KEYWORDS: dict[str, set[str]] = {
    "mission_planning": {"规划", "航线", "航点", "巡检", "光伏", "覆盖", "qgc", "plan", "mission", "route", "survey", "grid"},
    "preflight_check": {"飞前", "准备", "检查", "电量", "载荷", "gps", "rtk", "ready", "preflight"},
    "flight_monitor": {"遥测", "监控", "电量", "链路", "高度", "距离", "gps", "telemetry", "monitor"},
    "incident_response": {"异常", "告警", "失联", "低电量", "返航", "处置", "incident", "emergency", "risk"},
    "data_analysis": {"识别", "检测", "缺陷", "热斑", "裂纹", "遮挡", "analysis", "detect", "defect"},
    "report": {"报告", "生成", "导出", "总结", "report", "export", "draft"},
    "fleet_dispatch": {"机队", "调度", "机场", "分配", "dock", "fleet", "dispatch", "assign"},
    "direct_drone_command": {"起飞", "降落", "返航", "悬停", "拍照", "录像", "云台", "takeoff", "land", "return"},
}

PERMISSION_RANK: dict[str, int] = {
    PermissionLevel.L0_READ.value: 0,
    PermissionLevel.L1_ANALYSIS.value: 1,
    PermissionLevel.L2_DRAFT.value: 2,
    PermissionLevel.L3_BUSINESS_WRITE.value: 3,
    PermissionLevel.L4_SAFETY_CRITICAL.value: 4,
    PermissionLevel.L5_FORBIDDEN.value: 5,
}

ROUTE_MAX_PERMISSION: dict[str, int] = {
    "general_chat": -1,
    "data_analysis": 1,
    "flight_monitor": 1,
    "preflight_check": 2,
    "mission_planning": 2,
    "fleet_dispatch": 2,
    "report": 3,
    "incident_response": 4,
    "direct_drone_command": 4,
}

TOKEN_RE = re.compile(r"[A-Za-z0-9_]+|[\u4e00-\u9fff]{1,4}")


def max_tools_per_agent() -> int:
    """Return configurable prompt-facing tool budget."""

    raw = os.getenv("SKYOPS_MAX_TOOLS_PER_AGENT", str(DEFAULT_MAX_TOOLS_PER_AGENT))
    try:
        value = int(raw)
    except ValueError:
        return DEFAULT_MAX_TOOLS_PER_AGENT
    return max(1, value)


def tool_scorer_candidate_limit() -> int:
    """Return how many prefiltered tools should reach the query-tool scorer."""

    raw = os.getenv("SKYOPS_TOOL_SCORER_CANDIDATES", str(DEFAULT_TOOL_SCORER_CANDIDATES))
    try:
        value = int(raw)
    except ValueError:
        return DEFAULT_TOOL_SCORER_CANDIDATES
    return max(1, value)


def select_tools_for_agent(
    *,
    message: str,
    route: str,
    agent: str,
    manifest: dict[str, Any],
    skill: dict[str, Any] | None = None,
    playbook: ToolchainPlaybook | None = None,
    max_tools: int | None = None,
) -> dict[str, Any]:
    """Return a small prompt-facing manifest for one agent.

    Required playbook tools are always retained. If they exceed ``max_tools``,
    the returned manifest intentionally goes over budget and records that in
    ``filter_debug`` instead of dropping a contract-critical tool.
    """

    budget = max_tools or max_tools_per_agent()
    route_name = route or manifest.get("agent") or agent
    agent_group = agent_route_for_name(agent) or agent_route_for_name(str(manifest.get("agent") or "")) or str(manifest.get("agent") or agent)
    route_playbook = playbook or get_toolchain_playbook(route_name)
    required_tools = tuple(route_playbook.required_tools_for_agent(agent) if route_playbook else ())
    if not required_tools and agent_group != agent:
        required_tools = tuple(route_playbook.required_tools_for_agent(agent_group) if route_playbook else ())
    if not required_tools and route_playbook:
        required_tools = tuple(
            dict.fromkeys(
                tool
                for node in route_playbook.nodes
                if (agent_route_for_name(node.agent) or node.agent) == agent_group
                for tool in node.required_tools
            )
        )

    mcp_tools = [tool for tool in manifest.get("mcp_tools", []) if isinstance(tool, dict)]
    if not mcp_tools:
        return _with_filter_debug(manifest, [], required_tools, budget, route_name, agent, skill, over_budget=False)

    required_names = set(required_tools)
    preliminary_candidates: list[tuple[float, dict[str, Any], dict[str, Any]]] = []
    for tool in mcp_tools:
        if not _permission_allowed(tool, route_name, required=tool.get("name") in required_names):
            continue
        score, reasons = _score_tool(message, route_name, agent_group, tool, required=tool.get("name") in required_names, skill=skill)
        preliminary_candidates.append((score, tool, reasons))

    compact_query = _compact_tool_query(message, route_name, agent_group)
    candidate_limit = tool_scorer_candidate_limit()
    candidates_for_scorer = _prefilter_for_query_tool_scorer(preliminary_candidates, required_names, candidate_limit)
    candidates: list[tuple[float, dict[str, Any], dict[str, Any]]] = []
    for score, tool, reasons in candidates_for_scorer:
        scorer_score, scorer_reasons = _query_tool_scorer(compact_query, route_name, agent_group, tool)
        merged_reasons = {**reasons, "query_tool_scorer": scorer_reasons}
        candidates.append((score + scorer_score, tool, merged_reasons))

    by_name = {str(tool.get("name")): (score, tool, reasons) for score, tool, reasons in candidates}
    selected_names: list[str] = []
    for name in required_tools:
        if name in by_name and name not in selected_names:
            selected_names.append(name)

    optional = sorted(
        (item for item in candidates if item[1].get("name") not in selected_names),
        key=lambda item: (-item[0], str(item[1].get("name") or "")),
    )
    limit = budget if len(selected_names) <= budget else len(selected_names)
    for _, tool, _ in optional:
        if len(selected_names) >= limit:
            break
        name = str(tool.get("name") or "")
        if name and name not in selected_names:
            selected_names.append(name)

    score_debug = {
        name: {
            "score": round(by_name[name][0], 3),
            "reasons": by_name[name][2],
        }
        for name in selected_names
        if name in by_name
    }
    selected_set = set(selected_names)
    selected_mcp_tools = [tool for tool in mcp_tools if tool.get("name") in selected_set]
    return _with_filter_debug(
        manifest,
        selected_mcp_tools,
        required_tools,
        budget,
        route_name,
        agent,
        skill,
        over_budget=len(required_tools) > budget,
        dropped_count=max(0, len(mcp_tools) - len(selected_mcp_tools)),
        score_debug=score_debug,
        scorer_debug={
            "source": "rules_query_tool_scorer",
            "candidate_limit": candidate_limit,
            "prefiltered_count": len(candidates_for_scorer),
            "initial_candidate_count": len(preliminary_candidates),
            "compact_query": compact_query,
            "input_fields": ["rewritten_query", "route", "agent", "tool_name", "tool_desc"],
        },
    )


def filter_agent_cards_for_planner(
    *,
    message: str,
    route: str,
    agent_cards: dict[str, dict[str, Any]],
    max_tools: int | None = None,
) -> dict[str, dict[str, Any]]:
    """Return agent cards with route-aware filtered manifests for DAG planning."""

    playbook = get_toolchain_playbook(route)
    allowed_agents = playbook.allowed_agents if playbook else set()
    filtered: dict[str, dict[str, Any]] = {}
    for card_name, card in agent_cards.items():
        if not isinstance(card, dict):
            continue
        manifest = card.get("tool_manifest") if isinstance(card.get("tool_manifest"), dict) else {}
        manifest_agent = str(manifest.get("agent") or card_name)
        include = not allowed_agents or manifest_agent in {agent_route_for_name(agent) or agent for agent in allowed_agents}
        if route == "general_chat":
            include = card_name == "general_agent"
        if not include:
            continue
        small_manifest = select_tools_for_agent(
            message=message,
            route=route,
            agent=manifest_agent,
            manifest=manifest,
            skill=None,
            playbook=playbook,
            max_tools=max_tools,
        )
        filtered[card_name] = {**card, "tool_manifest": small_manifest}
    return filtered


def _with_filter_debug(
    manifest: dict[str, Any],
    selected_mcp_tools: list[dict[str, Any]],
    required_tools: tuple[str, ...],
    budget: int,
    route: str,
    agent: str,
    skill: dict[str, Any] | None,
    *,
    over_budget: bool,
    dropped_count: int = 0,
    score_debug: dict[str, Any] | None = None,
    scorer_debug: dict[str, Any] | None = None,
) -> dict[str, Any]:
    selected_mcp_names = {str(tool.get("name") or "") for tool in selected_mcp_tools}
    selected_canonical = [
        tool
        for tool in manifest.get("canonical_tools", [])
        if isinstance(tool, dict) and (not tool.get("mcp_tool") or tool.get("mcp_tool") in selected_mcp_names)
    ]
    selected_mappings = {
        function_name: mcp_name
        for function_name, mcp_name in manifest.get("canonical_mappings", {}).items()
        if mcp_name in selected_mcp_names
    }
    selected_function_names = set(selected_mappings)
    selected_nlu = [
        tool
        for tool in manifest.get("nlu_intent_tools", [])
        if isinstance(tool, dict)
        and isinstance(tool.get("function"), dict)
        and tool["function"].get("name") in selected_function_names
    ]
    return {
        **manifest,
        "canonical_tools": selected_canonical,
        "nlu_intent_tools": selected_nlu,
        "function_tools": selected_nlu,
        "mcp_tools": selected_mcp_tools,
        "canonical_mappings": selected_mappings,
        "selected_mcp_tools": [tool.get("name") for tool in selected_mcp_tools],
        "required_tools": list(required_tools),
        "dropped_tools_count": dropped_count,
        "filter_debug": {
            "strategy": "manifest_rule_prefilter_query_tool_scorer",
            "route": route,
            "agent": agent,
            "max_tools": budget,
            "selected_count": len(selected_mcp_tools),
            "required_count": len(required_tools),
            "over_budget_required": over_budget,
            "skill_id": skill.get("skill_id") if isinstance(skill, dict) else None,
            "scorer": scorer_debug or {"source": "skipped"},
            "score_debug": score_debug or {},
        },
    }


def _prefilter_for_query_tool_scorer(
    candidates: list[tuple[float, dict[str, Any], dict[str, Any]]],
    required_names: set[str],
    limit: int,
) -> list[tuple[float, dict[str, Any], dict[str, Any]]]:
    """Keep required tools plus the best cheap-rule candidates for reranking."""

    required = [item for item in candidates if str(item[1].get("name") or "") in required_names]
    selected_names = {str(item[1].get("name") or "") for item in required}
    optional = sorted(
        (item for item in candidates if str(item[1].get("name") or "") not in selected_names),
        key=lambda item: (-item[0], str(item[1].get("name") or "")),
    )
    remaining = max(0, limit - len(required))
    return required + optional[:remaining]


def _compact_tool_query(message: str, route: str, agent: str) -> str:
    """Build the short query used by the tool recall scorer.

    It intentionally avoids full history and memory. The input mirrors the
    future BERT pair scorer: rewritten_query + route + agent.
    """

    text = " ".join(str(message).split())
    if len(text) > 220:
        text = text[:220]
    return f"[QUERY] {text} [ROUTE] {route} [AGENT] {agent}"


def _query_tool_scorer(compact_query: str, route: str, agent: str, tool: dict[str, Any]) -> tuple[float, dict[str, Any]]:
    """Score one compact query/tool pair.

    This is the swappable seam for a BERT cross-encoder. The current rule scorer
    keeps the runtime dependency-free while preserving the same input contract.
    """

    tool_text = " ".join(
        str(tool.get(key) or "")
        for key in ("name", "namespace", "category", "description", "permission_level")
    )
    query_tokens = _tokens(" ".join([compact_query, _query_expansion(compact_query, route)]))
    tool_tokens = _tokens(tool_text)
    overlap = sorted((set(query_tokens) & set(tool_tokens)))[:8]
    relevance = _bm25_like(query_tokens, tool_tokens)
    score = min(240.0, relevance * 24.0 + len(overlap) * 18.0)
    return score, {
        "source": "rules",
        "score": round(score, 3),
        "route": route,
        "agent": agent,
        "tool_name": tool.get("name"),
        "overlap": overlap,
    }


def _score_tool(
    message: str,
    route: str,
    agent_group: str,
    tool: dict[str, Any],
    *,
    required: bool,
    skill: dict[str, Any] | None,
) -> tuple[float, dict[str, Any]]:
    name = str(tool.get("name") or "")
    category = str(tool.get("category") or "")
    namespace = str(tool.get("namespace") or category or name.split(".", 1)[0])
    description = str(tool.get("description") or "")
    query_tokens = _tokens(" ".join([message, _query_expansion(message, route), " ".join(ROUTE_KEYWORDS.get(route, set()))]))
    doc_tokens = _tokens(" ".join([name, category, namespace, description]))
    overlap = set(query_tokens) & set(doc_tokens)
    score = _bm25_like(query_tokens, doc_tokens)
    reasons: dict[str, Any] = {"bm25_like": round(score, 3)}

    if required:
        score += 10000
        reasons["required_by_playbook"] = True
    if category in ROUTE_CATEGORY_HINTS.get(route, set()) or namespace in ROUTE_CATEGORY_HINTS.get(route, set()):
        score += 300
        reasons["route_namespace_match"] = True
    if category in AGENT_CATEGORY_HINTS.get(agent_group, set()) or namespace in AGENT_CATEGORY_HINTS.get(agent_group, set()):
        score += 120
        reasons["agent_namespace_match"] = True
    if overlap:
        score += min(160, 25 * len(overlap))
        reasons["keyword_overlap"] = sorted(overlap)[:8]
    if tool.get("implementation_status") == "implemented":
        score += 60
        reasons["implemented"] = True
    if _skill_matches(tool, skill):
        score += 80
        reasons["skill_tag_match"] = True
    if tool.get("permission_level") == PermissionLevel.L5_FORBIDDEN.value:
        score -= 2000
        reasons["forbidden_penalty"] = True
    return score, reasons


def _permission_allowed(tool: dict[str, Any], route: str, *, required: bool) -> bool:
    permission = str(tool.get("permission_level") or "")
    rank = PERMISSION_RANK.get(permission, 99)
    if permission == PermissionLevel.L5_FORBIDDEN.value:
        return route == "direct_drone_command" and required
    if required:
        return True
    return rank <= ROUTE_MAX_PERMISSION.get(route, 2)


def _skill_matches(tool: dict[str, Any], skill: dict[str, Any] | None) -> bool:
    if not isinstance(skill, dict):
        return False
    skill_id = str(skill.get("skill_id") or "")
    text = " ".join(str(tool.get(key) or "") for key in ("name", "category", "namespace", "description")).lower()
    if skill_id == "solar_inspection_skill":
        return any(token in text for token in ("solar", "panel", "光伏", "thermal", "hotspot", "survey", "grid"))
    if skill_id == "mapping_skill":
        return any(token in text for token in ("mapping", "slam", "map", "orthomosaic", "geo", "qgc"))
    if skill_id == "security_patrol_skill":
        return any(token in text for token in ("tracking", "perception", "person", "vehicle", "patrol", "target"))
    return False


def _query_expansion(message: str, route: str) -> str:
    """Expand common Chinese operator terms into catalog English tokens.

    English: this is a tiny dictionary-based semantic bridge for first-version
    coarse filtering. It improves Chinese-to-English tool-name recall without
    adding embedding latency or model dependencies.
    中文：这是轻量中英同义扩展，用来让“目标跟踪丢失”命中
    ``tracking.detect_track_loss`` 这类英文工具名。
    """

    text = message.lower()
    expansions: list[str] = []
    rules: list[tuple[tuple[str, ...], str]] = [
        (("跟踪", "目标"), "tracking target track confidence reidentify associate detections"),
        (("丢失", "失去"), "loss lost detect_track_loss"),
        (("车辆", "车"), "vehicle detect_vehicle perception"),
        (("人员", "人"), "person detect_person perception"),
        (("热斑", "温升"), "hotspot thermal anomaly panel detect_panel_hotspot"),
        (("裂纹", "破损"), "crack detect_panel_crack defect"),
        (("遮挡", "阴影"), "shadow soiling detect_panel_shadow defect"),
        (("分割",), "segment segmentation scene"),
        (("建图", "正射", "测绘"), "mapping orthomosaic slam map geotiff point cloud"),
        (("覆盖", "网格", "扫描"), "coverage lawnmower survey grid pattern"),
        (("两架", "多机", "分区域"), "multi drone coverage optimize_multi_drone_coverage assignment"),
        (("机队", "调度", "分配"), "fleet dispatch task assignment rank priority"),
        (("机场", "机库", "dock"), "dock fleet plan_dock_return availability"),
        (("日志", "trace", "审计"), "logs trace audit tool_traces flight_log"),
        (("载荷", "热成像", "相机"), "payload camera thermal storage calibration"),
        (("链路", "信号"), "link diagnostics telemetry"),
        (("电量", "电池"), "battery energy telemetry"),
        (("返航",), "return home emergency procedure risk"),
    ]
    for triggers, words in rules:
        if any(trigger in text for trigger in triggers):
            expansions.append(words)
    if route in {"flight_monitor", "incident_response"} and "tracking" in " ".join(expansions):
        expansions.append("tracking detect_track_loss score_track_confidence")
    if route == "fleet_dispatch":
        expansions.append("fleet optimize assignment multi_drone_coverage dock")
    return " ".join(expansions)


def _tokens(text: str) -> list[str]:
    return [match.group(0).lower() for match in TOKEN_RE.finditer(text)]


def _bm25_like(query_tokens: list[str], doc_tokens: list[str]) -> float:
    if not query_tokens or not doc_tokens:
        return 0.0
    doc_counts = Counter(doc_tokens)
    doc_len = max(1, len(doc_tokens))
    score = 0.0
    for token in dict.fromkeys(query_tokens):
        tf = doc_counts.get(token, 0)
        if tf <= 0:
            continue
        idf = math.log(1 + (1 + len(doc_tokens)) / (1 + tf))
        score += idf * ((tf * 2.2) / (tf + 1.2 * (0.25 + 0.75 * doc_len / 24)))
    return score
