# SkyOps LLM Tools Catalog

本文档统一整理 SkyOps 当前 LLM 相关工具：canonical tools、NLU intent tools、MCP tools 和 skills。源码统一位于 `backend/app/llm_tools/`。

`tool_registry.py` 是所有工具类型的统一入口。底层 canonical 数据仍由 `canonical_tool_registry.py` 承载；NLU intent tools 不再手写维护，它们由 canonical tool 投影生成，只负责 intent/slots。MCP tools 是唯一后端能力入口，负责 Mock/审批/阻断/审计。

## 目录结构

| 路径 | 内容 |
|---|---|
| `backend/app/llm_tools/tool_registry.py` | 统一工具入口：intent function tools、MCP tools、canonical manifest、allowed-tools 子集、召回 catalog。 |
| `backend/app/llm_tools/canonical_tool_registry.py` | 底层 canonical 数据表：canonical capability、NLU intent schema、keyword recall、MCP 映射、权限和执行模式。 |
| `backend/app/llm_tools/function_tools/` | 兼容导出层；不要在这里新增语义。LLM function-call schema 从 canonical registry 生成。 |
| `backend/app/llm_tools/mcp_tools/` | MCP 风格后端能力目录、权限等级、Mock 工具适配器和未来 adapter 合约。 |
| `backend/app/llm_tools/skills/` | 业务技能/领域 playbook，用于选择任务流程、默认站点和需要的能力组合。 |

## 控制权限等级

| 等级 | 名称 | 默认控制策略 |
|---|---|---|
| `L0_READ` | L0_READ | 自动允许；记录审计。 |
| `L1_ANALYSIS` | L1_ANALYSIS | 自动允许；仅分析/校验；记录审计。 |
| `L2_DRAFT` | L2_DRAFT | 自动允许；仅生成草案或模拟结果；记录审计。 |
| `L3_BUSINESS_WRITE` | L3_BUSINESS_WRITE | 必须创建人工审批请求；审批前不执行写入。 |
| `L4_SAFETY_CRITICAL` | L4_SAFETY_CRITICAL | 必须创建人工审批请求；MVP 不直接控制真实无人机。 |
| `L5_FORBIDDEN` | L5_FORBIDDEN | 直接返回 blocked；必须写审计日志。 |

安全边界：所有 drone-facing 行为必须经过 Mock MCP tools 或未来 adapter 接口；安全关键命令必须创建审批请求；禁用命令必须返回 `blocked` 并写审计日志。

## NLU Intent Tools

NLU intent tools 是发送给 OpenAI-compatible function calling 的意图 schema。它们只负责 NLU 分类和槽位抽取，不直接执行无人机控制。代码中为了兼容旧接口仍可能出现 `function_tools` 字段，但新的 manifest 字段是 `nlu_intent_tools`。

| 名称 | 功能 | 控制权限等级 | 描述 |
|---|---|---|---|
| `Drone_Takeoff` | 起飞 | `L4_SAFETY_CRITICAL` | 识别用户起飞意图。安全关键动作，仅能生成审批建议，不能直接执行。 |
| `Drone_Land` | 降落 | `L4_SAFETY_CRITICAL` | 识别用户降落意图。安全关键动作，需要审批。 |
| `Drone_Hover` | 悬停 | `L2_DRAFT` | 识别悬停/停住意图。 |
| `Drone_Ascend` | 上升 | `L2_DRAFT` | 识别上升/升高意图。 槽位:height。 |
| `Drone_Descend` | 下降 | `L2_DRAFT` | 识别下降/降低意图。 槽位:height。 |
| `Drone_Move` | 移动 | `L2_DRAFT` | 识别前后左右移动意图。 槽位:direction, distance。 |
| `Drone_Turn` | 转向 | `L2_DRAFT` | 识别左转、右转、调头等转向意图。 槽位:direction, angle。 |
| `Drone_Return_Home` | 返航 | `L4_SAFETY_CRITICAL` | 识别返航意图。安全关键动作，需要人工审批。 槽位:reason。 |
| `Camera_Take_Photo` | 拍照 | `L2_DRAFT` | 识别拍照或截图意图。 |
| `Camera_Start_Record` | 开始录像 | `L2_DRAFT` | 识别开始录像意图。 |
| `Camera_Stop_Record` | 停止录像 | `L2_DRAFT` | 识别停止录像意图。 |
| `Gimbal_Control` | 云台控制 | `L2_DRAFT` | 识别云台俯仰、偏航、横滚控制意图。 槽位:pitch, yaw, roll。 |
| `Camera_Zoom` | 相机变焦 | `L2_DRAFT` | 识别相机变焦、拉近、拉远意图。 槽位:zoom_level。 |
| `Mission_Set_Route` | 设置航线 | `L2_DRAFT` | 识别设置航线、航点、规划航线意图。 槽位:site, altitude, mission_type。 |
| `Mission_Start_Cruise` | 开始巡航 | `L4_SAFETY_CRITICAL` | 识别开始巡航或执行任务意图。 槽位:mission_id。 |
| `Mission_Save` | 保存任务 | `L3_BUSINESS_WRITE` | 识别保存任务或保存航线意图。 |
| `Query_Battery` | 查询电量 | `L0_READ` | 识别查询电量意图。 |
| `Query_Signal` | 查询信号 | `L0_READ` | 识别查询信号或图传质量意图。 |
| `Query_GPS` | 查询GPS | `L0_READ` | 识别查询 GPS、定位、卫星状态意图。 |
| `Query_Altitude_Distance` | 查询高度距离 | `L0_READ` | 识别查询高度、距离、飞多高、飞多远意图。 |
| `Query_Flight_Status` | 查询飞行状态 | `L0_READ` | 识别查询飞行状态或机体状态意图。 |
| `Safety_Emergency_Stop` | 紧急停机 | `L4_SAFETY_CRITICAL` | 识别紧急停机/急停意图。极高风险，仅能进入安全审批链路。 |
| `Safety_Obstacle_Avoidance` | 避障设置 | `L3_BUSINESS_WRITE` | 识别避障或障碍相关设置意图。 |
| `Environment_Query_Weather` | 查询天气 | `L0_READ` | 识别天气、风力、适飞条件查询意图。 槽位:location, time。 |
| `Environment_Check_NoFlyZone` | 检查禁飞区 | `L0_READ` | 识别禁飞区、限飞、空域检查意图。 槽位:location。 |
| `Unknown` | 未知 | `L5_FORBIDDEN` | 无法识别或不支持的无人机地面站意图。 |

## MCP Tools

MCP tools 是系统后端能力目录。所有调用必须经过 `MCPGateway -> ToolPolicy -> Mock Tool / Future Adapter`，由网关统一处理审批、阻断和审计。

| 名称 | 功能 | 控制权限等级 | 描述 |
|---|---|---|---|
| `drone.get_vehicle_state` | drone / implemented | `L0_READ` | Read vehicle metadata and runtime state snapshot. |
| `drone.get_payload_status` | drone / implemented | `L0_READ` | Read RGB/thermal payload readiness and storage status. |
| `drone.get_realtime_telemetry` | drone / implemented | `L0_READ` | Read current telemetry such as battery, altitude, link, GPS, and distance. |
| `drone.execute_guarded_command` | drone / stub | `L4_SAFETY_CRITICAL` | Request approval for guarded drone command execution. |
| `mission.generate_coverage_route` | mission / implemented | `L2_DRAFT` | Generate a mock grid/coverage route draft. |
| `mission.validate_mission_route` | mission / implemented | `L1_ANALYSIS` | Validate route shape and geofence clearance. |
| `mission.estimate_task_duration` | mission / implemented | `L1_ANALYSIS` | Estimate mission duration and battery usage. |
| `mission.create_scheduled_mission` | mission / stub | `L3_BUSINESS_WRITE` | Create or schedule a mission after approval. |
| `safety.run_preflight_check` | safety / implemented | `L1_ANALYSIS` | Run preflight readiness checks. |
| `safety.evaluate_route_risk` | safety / implemented | `L1_ANALYSIS` | Evaluate route risk and approval need. |
| `safety.detect_flight_risk` | safety / implemented | `L1_ANALYSIS` | Detect in-flight risk from telemetry. |
| `safety.get_emergency_procedure` | safety / implemented | `L1_ANALYSIS` | Return recommended emergency handling procedure. |
| `fleet.get_fleet_status` | fleet / implemented | `L0_READ` | Read fleet, dock, and vehicle availability. |
| `fleet.optimize_task_assignment` | fleet / implemented | `L2_DRAFT` | Draft drone/dock assignment for a task. |
| `media.run_defect_detection` | media / implemented | `L1_ANALYSIS` | Run mock inspection defect detection. |
| `report.generate_report_draft` | report / implemented | `L2_DRAFT` | Generate report draft from inspection findings. |
| `report.export_report` | report / stub | `L3_BUSINESS_WRITE` | Export a report after approval. |
| `approval.request_approval` | approval / stub | `L3_BUSINESS_WRITE` | Create human approval request. |
| `maps.regeocode` | maps / implemented | `L0_READ` | Convert coordinates to address context. |
| `maps.geo` | maps / implemented | `L0_READ` | Convert address/place text to coordinates. |
| `maps.weather` | maps / implemented | `L0_READ` | Read weather for location context. |
| `safety.weather_flyability` | safety / implemented | `L1_ANALYSIS` | Analyze weather suitability for flight. |
| `safety.maps_check_no_fly_zone` | safety / implemented | `L1_ANALYSIS` | Mock no-fly-zone check. |
| `audit.record_tool_call` | audit / stub | `L0_READ` | Record or expose audit event metadata. |
| `mission.build_mission_spec` | mission / implemented | `L2_DRAFT` | Normalize operator intent into a structured MissionSpec draft. |
| `qgc.plan.parse_plan_file` | qgc_plan / implemented | `L0_READ` | Parse QGroundControl .plan JSON into SkyOps mission objects. |
| `qgc.plan.export_plan_file` | qgc_plan / implemented | `L2_DRAFT` | Export SkyOps route draft as QGC-compatible .plan JSON. |
| `mission.compute_plan_statistics` | mission / implemented | `L1_ANALYSIS` | Calculate waypoint count, route length, duration, and battery estimate. |
| `mission.generate_survey_grid` | mission / implemented | `L2_DRAFT` | Generate area/survey grid route for solar field or site inspection. |
| `mission.generate_corridor_scan` | mission / stub | `L2_DRAFT` | Generate corridor route for road, river, pipe, or perimeter inspection. |
| `mission.insert_camera_actions` | mission / implemented | `L2_DRAFT` | Add photo/video or distance-trigger camera actions to route draft. |
| `mission.insert_gimbal_actions` | mission / implemented | `L2_DRAFT` | Add gimbal pitch/yaw actions to route draft. |
| `mission.normalize_waypoints` | mission / stub | `L1_ANALYSIS` | Normalize altitude, speed, camera actions, and waypoint schema. |
| `mission.validate_mission_items` | mission / implemented | `L1_ANALYSIS` | Validate planned mission items before upload or simulation. |
| `mission.request_plan_upload` | mission / stub | `L4_SAFETY_CRITICAL` | Create approval request for future vehicle mission upload. |
| `safety.validate_geofence` | safety / implemented | `L1_ANALYSIS` | Check route against polygon/circle geofence constraints. |
| `safety.generate_geofence` | safety / implemented | `L2_DRAFT` | Draft geofence from site boundary or operator input. |
| `safety.generate_rally_points` | safety / implemented | `L2_DRAFT` | Recommend safe rally or alternate landing points. |
| `safety.validate_rally_points` | safety / stub | `L1_ANALYSIS` | Check rally points for distance, terrain, and boundary constraints. |
| `safety.evaluate_return_path` | safety / stub | `L1_ANALYSIS` | Estimate return-to-home or rally feasibility from current state. |
| `vehicle.get_heartbeat_status` | vehicle / stub | `L0_READ` | Read mock heartbeat, online/offline, system id, and component id. |
| `vehicle.list_connected_vehicles` | vehicle / stub | `L0_READ` | List known or connected vehicles for multi-vehicle operations. |
| `vehicle.get_active_vehicle` | vehicle / stub | `L0_READ` | Return the currently selected vehicle context. |
| `vehicle.get_flight_readiness` | vehicle / stub | `L1_ANALYSIS` | Explain ready/not-ready state and blockers. |
| `vehicle.get_telemetry_snapshot` | vehicle / stub | `L0_READ` | Return QGC Fly View-like telemetry and navigation state snapshot. |
| `vehicle.get_mode_status` | vehicle / stub | `L0_READ` | Read flight mode, armed state, and failsafe state. |
| `vehicle.get_parameter_summary` | vehicle / stub | `L0_READ` | Read selected parameter groups without changing them. |
| `vehicle.detect_state_anomaly` | vehicle / stub | `L1_ANALYSIS` | Detect low battery, weak GPS, link degradation, and high wind. |
| `vehicle.request_mode_change` | vehicle / stub | `L4_SAFETY_CRITICAL` | Create approval request for future flight mode change. |
| `mavlink.decode_message` | mavlink / stub | `L0_READ` | Decode one MAVLink message into structured fields. |
| `mavlink.inspect_stream` | mavlink / stub | `L0_READ` | Summarize mock MAVLink stream like a MAVLink Inspector. |
| `mavlink.get_message_rates` | mavlink / stub | `L0_READ` | Read observed MAVLink message rates. |
| `mavlink.request_message_interval` | mavlink / stub | `L3_BUSINESS_WRITE` | Request message-rate change through approval or mock path. |
| `mavlink.validate_mission_items` | mavlink / stub | `L1_ANALYSIS` | Validate mission items against MAVLink constraints. |
| `mavlink.simulate_mission_upload` | mavlink / stub | `L2_DRAFT` | Simulate mission upload protocol without touching a real vehicle. |
| `mavlink.simulate_mission_download` | mavlink / stub | `L0_READ` | Simulate mission download protocol. |
| `mavlink.get_adapter_capabilities` | mavlink / stub | `L0_READ` | Report PX4, ArduPilot, Mock, or RflySim adapter capability flags. |
| `mavlink.check_signing_status` | mavlink / stub | `L1_ANALYSIS` | Check mock link signing and protocol security status. |
| `mavlink.build_command_long` | mavlink / stub | `L2_DRAFT` | Build COMMAND_LONG payload for inspection only; do not execute. |
| `logs.list_vehicle_logs` | logs / stub | `L0_READ` | List mock vehicle logs. |
| `logs.request_log_download` | logs / stub | `L3_BUSINESS_WRITE` | Request log download through approval or workflow path. |
| `diagnostics.run_link_check` | diagnostics / stub | `L1_ANALYSIS` | Analyze link health and message loss. |
| `diagnostics.run_protocol_check` | diagnostics / stub | `L1_ANALYSIS` | Analyze protocol compatibility and adapter readiness. |

## Forbidden MCP Tools

以下工具无论调用来源如何都映射到 `L5_FORBIDDEN`。

| 名称 | 功能 | 控制权限等级 | 描述 |
|---|---|---|---|
| `drone.arm_and_takeoff` | forbidden safety boundary | `L5_FORBIDDEN` | 直接返回 `blocked`，写入审计日志，不创建真实无人机控制链路。 |
| `drone.direct_attitude_control` | forbidden safety boundary | `L5_FORBIDDEN` | 直接返回 `blocked`，写入审计日志，不创建真实无人机控制链路。 |
| `safety.disable_failsafe` | forbidden safety boundary | `L5_FORBIDDEN` | 直接返回 `blocked`，写入审计日志，不创建真实无人机控制链路。 |
| `safety.disable_return_home` | forbidden safety boundary | `L5_FORBIDDEN` | 直接返回 `blocked`，写入审计日志，不创建真实无人机控制链路。 |
| `safety.override_geofence` | forbidden safety boundary | `L5_FORBIDDEN` | 直接返回 `blocked`，写入审计日志，不创建真实无人机控制链路。 |

## Skills

Skills 是高层业务能力包，不是低层执行工具。它们用于选择领域流程、默认站点、推荐 function tools 和 MCP tools。

| 名称 | 功能 | 控制权限等级 | 描述 |
|---|---|---|---|
| `solar_inspection_skill` | 光伏巡检技能 | `L2_DRAFT` | 用于光伏板热斑、遮挡、缺陷识别和巡检报告生成。 默认站点:solar_site_A。关键词:光伏, 热斑, 遮挡, 巡检, 太阳能板。 |
| `security_patrol_skill` | 安防巡逻技能 | `L2_DRAFT` | 用于园区巡逻、异常目标发现和事件上报。 默认站点:security_site_A。关键词:巡逻, 安防, 入侵, 围栏, 异常目标。 |
| `mapping_skill` | 测绘建图技能 | `L2_DRAFT` | 用于区域航测、正射影像和三维建模任务。 默认站点:mapping_site_A。关键词:测绘, 建图, 正射, 三维, 航测。 |

## Agent Tool Manifests

主 Agent 不再把全局工具池直接暴露给所有子 Agent。每个 specialist agent 通过 `agent_tool_manifest.py` 获得自己的统一工具目录，目录由 `tool_registry.py` 生成，同时包含 NLU intent tools、MCP tools 和 canonical mappings。

| Agent | NLU intent tools 用途 | MCP tools 用途 | 去重规则 |
|---|---|---|---|
| `mission_agent` | 识别航线、任务、保存、空域相关意图 | 生成航线草案、校验路线、估算时长、生成调度草案 | `Mission_Set_Route` 映射到 `mission.generate_coverage_route` |
| `safety_agent` | 识别状态、返航、天气、禁飞区和安全相关意图 | 飞前检查、遥测风险、应急建议、审批请求 | 安全关键 function 映射到 `drone.execute_guarded_command` |
| `inspection_agent` | 识别媒体/巡检分析相关意图 | 执行缺陷识别、读取日志 | 媒体控制不直连真机，只返回 Mock 能力 |
| `report_agent` | 识别报告保存/生成相关意图 | 生成报告草稿、请求导出审批 | 导出属于 `L3_BUSINESS_WRITE` |
| `command_agent` | 识别飞控/相机/云台直接命令 | guarded command、状态读取、审批请求 | function 负责 NLU，MCP 负责审批/Mock 后端 |
| `general_agent` | 无 NLU intent tools | 无 MCP tools | 不执行工具 |

运行时约束：已知子 Agent 调用 MCP 工具时，`MCPGateway` 会校验工具是否在该 Agent manifest 内；不在目录内会返回 `blocked` 并写审计日志。

## Agent Cards And Route-specific TaskGraph Planner

```text
用户输入
-> 主 Agent 输入改写 prompt
-> 主 Agent 仲裁 prompt / AgentRouter
-> route 后可选 skill hint：select_skill(message, context)
-> Route-specific TaskGraph Planner 展开 agent-level TaskGraph
-> TaskGraph 节点是 agent-level task，并携带 Agent Card
-> 主 Agent 通过 AgentTaskEnvelope 下发任务
-> specialist agent 获取自己的 tool manifest
-> NLU intent tools 做意图/槽位识别，MCP tools 通过 MCPGateway 执行 Mock/审批/阻断
-> 子 Agent 返回 AgentTaskResult artifacts
-> 主 Agent 汇总所有子 Agent artifacts、审批、阻断和 trace
-> NLG prompt 生成最终回复
```

Agent Card 披露给主 Agent 的信息包括：Agent 名称、能力描述、输入 schema、输出 schema、关联 skills、最高权限等级、可用工具 manifest 和披露策略。Agent Card 不披露 secrets、raw chain-of-thought、私有记忆或隐藏 prompt。

当前 route-specific TaskGraph 模板：

| Route | Main Agent TaskGraph |
|---|---|
| `mission_planning` | `mission_planning -> {preflight_check, fleet_dispatch}` |
| `data_analysis` | `data_analysis -> report` |
| `incident_response` | `flight_monitor -> incident_response` |
| `direct_drone_command` | `direct_drone_command` |
| 其他单 Agent route | 对应单个 agent-level task |

## 维护规则

- 新增用户意图或工具语义时，优先从 `tool_registry.py` 暴露，底层语义数据更新 `canonical_tool_registry.py`。`function_tools` 包只保留旧 import 的包级兼容导出，不再维护单独的 registry 或 intent_rules 模块。
- 新增 MCP capability 时，更新 `mcp_tools/catalog.py`；实现逻辑放在 Mock handler 或未来 adapter 后面，并在 `canonical_tool_registry.py` 中映射到对应 canonical tool，最后通过 `tool_registry.py` 对外暴露。
- 新增 safety-critical 或 business-write 能力时，使用 `L3_BUSINESS_WRITE` 或 `L4_SAFETY_CRITICAL`，不要绕过审批。
- 禁止真实无人机控制直接进入 MVP；需要先走 Mock MCP 工具或未来 adapter 接口。
- 禁用工具必须保持 `L5_FORBIDDEN`，并通过网关返回 `blocked` 与审计日志。
