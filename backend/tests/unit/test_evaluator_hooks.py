from app.evaluators import evaluate_mission_plan, evaluate_report_draft, run_final_result_hooks, run_post_agent_hooks


def test_mission_evaluator_blocks_hard_safety_violation() -> None:
    result = evaluate_mission_plan(
        {
            "waypoint_count": 8,
            "altitude_m": 150,
            "estimated_battery_usage_percent": 52,
            "risk_level": "medium",
            "validation": {"status": "needs_review"},
            "qgc_plan": {"fileType": "Plan"},
            "qgc_plan_review_required": True,
        }
    )

    assert result["status"] == "blocked"
    assert result["blocking_reason"]
    assert any(check["name"] == "altitude_hard_range" and check["severity"] == "blocker" for check in result["checks"])
    assert result["trace"]["must_not_upload"] is True


def test_report_evaluator_returns_structured_trace() -> None:
    result = evaluate_report_draft(
        {
            "report_id": "report_001",
            "flight_id": "flight_001",
            "status": "draft",
            "title": "A区光伏巡检报告草稿",
            "summary": "本次巡检发现高风险热斑，建议人工复核后安排检修。",
        }
    )

    assert result["status"] == "passed"
    assert result["trace"]["artifact_type"] == "report"


def test_post_agent_hooks_validate_direct_command_boundary() -> None:
    checks = run_post_agent_hooks(
        "direct_drone_command",
        {"tool": {"status": "approval_required", "approval_required": True, "executed": False}},
    )

    assert any(check["hook"] == "direct_command_approval_guard" and check["status"] == "passed" for check in checks)


def test_final_hooks_surface_needs_review_and_tool_trace() -> None:
    result = run_final_result_hooks(
        {
            "mission_plan": {
                "evaluation": {"evaluator": "mission_plan_quality", "status": "needs_review"},
                "_tool_trace": [{"tool_name": "mission.validate_mission_items"}],
            }
        }
    )

    assert result["status"] == "needs_review"
    assert any(check["hook"] == "final_evaluation_gate" for check in result["checks"])
