from app.domain.models import PermissionLevel
from app.mcp.tool_policy import ToolPolicy


def test_l0_to_l2_allowed_without_approval() -> None:
    policy = ToolPolicy()
    assert policy.is_allowed_without_approval(PermissionLevel.L0_READ)
    assert policy.is_allowed_without_approval(PermissionLevel.L1_ANALYSIS)
    assert policy.is_allowed_without_approval(PermissionLevel.L2_DRAFT)


def test_l3_and_l4_require_approval() -> None:
    policy = ToolPolicy()
    assert policy.requires_approval(PermissionLevel.L3_BUSINESS_WRITE)
    assert policy.requires_approval(PermissionLevel.L4_SAFETY_CRITICAL)


def test_forbidden_tool_maps_to_l5() -> None:
    assert ToolPolicy().permission_for("drone.arm_and_takeoff") == PermissionLevel.L5_FORBIDDEN


def test_planned_rflysim_ready_tools_have_expected_policy_levels() -> None:
    policy = ToolPolicy()
    assert policy.permission_for("mavlink.decode_message") == PermissionLevel.L0_READ
    assert policy.permission_for("mavlink.simulate_mission_upload") == PermissionLevel.L2_DRAFT
    assert policy.permission_for("vehicle.request_mode_change") == PermissionLevel.L4_SAFETY_CRITICAL
