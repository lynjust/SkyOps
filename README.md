# SkyOps Agent

SkyOps Agent is an MVP drone operations platform with a dashboard-first frontend, a right-side Agent Copilot, FastAPI backend agents, Mock MCP tools, human approval gates, audit logs, and YAML scenario replay.

The MVP does not connect to real drones, QGC, or RflySim. All drone-facing capabilities go through Mock MCP tools. Safety-critical actions require approval, and forbidden actions are blocked.

## Agentic Complexity Guardrails

SkyOps keeps agentic complexity measurable and bounded:

- NLU lives in `backend/app/infer_support.py` and only returns intent + slots.
- `canonical_tool_registry.py` is the single tool semantics source. NLU intent tools are classifiers; MCP tools are the only backend effect boundary.
- Draft outputs pass evaluator gates, such as mission-plan quality and report completeness, before final NLG presents them.
- Approval and audit records are appended to local JSONL files under `data/` by default, while in-memory repositories remain the runtime interface for the MVP.
- `benchmarks/regression_report.py` writes fixed regression metrics to `backend/benchmarks/reports/regression_metrics.json`.
- `/api/agent/trace/export` returns a sanitized route-specific TaskGraph/tool/evaluation trace without hidden prompts, secrets, or chain-of-thought.

Optional agentic stages are controlled by `[agentic]` in `config/config.ini`:

- `llm_rewrite_enabled`: use `REWRITE_SYSTEM_PROMPT` for context-aware rewrite, with deterministic fallback.
- `llm_dag_planner_enabled`: use `MAIN_DAG_PLANNER_PROMPT` as the Route-specific TaskGraph Planner to plan agent-level tasks from Agent Cards, with rule-based TaskGraph fallback.
- `llm_subagents_enabled`: run specialist subagents through `SubAgentRunner` with per-agent prompts from `backend/app/prompts/sub_agents.py`, with deterministic specialist fallback.

## One-Click Start

Configure the LLM API key and UDP interface in `config/config.ini`:

```ini
[llm]
provider = openai
base_url = https://api.openai.com/v1
model_id = gpt-4.1-mini
api_key = sk-your-api-key-here

[udp]
enabled = true
host = 127.0.0.1
port = 9050

[services]
nlu_enabled = true
rejection_enabled = true
intent_enabled = true
chat_enabled = true
dashboard_enabled = true
```

Start backend and frontend together:

```powershell
cd D:\skyops
.\start-skyops.ps1
```

Run without opening a browser:

```powershell
.\start-skyops.ps1 -NoBrowser
```


## Tool / Skill Folders

The backend keeps three resource types separate:

- `backend/app/llm_tools/function_tools/`: LLM function-call tool schemas. These are used by `infer.py` to classify Chinese drone commands and extract slots.
- `backend/app/llm_tools/mcp_tools/`: MCP tool catalog and permission metadata. These are backend capabilities guarded by the MCP gateway, approval policy, and audit logs.
- `backend/app/llm_tools/skills/`: domain skills such as `solar_inspection_skill`. Skills are higher-level business playbooks and may choose prompts, function tools, MCP tools, and workflow defaults.

中文说明：Function call tools 负责“识别用户想做什么”，MCP tools 负责“系统有什么能力”，skills 负责“某类业务任务如何组织流程”。



## Agent Routing

`/api/agent/chat` now uses `backend/app/agents/agent_router.py` before calling specialist agents.

Policy:

- Rules first: deterministic Chinese/English keywords route common requests.
- LLM optional enhancement: if `config/config.ini` contains `llm.base_url`, `llm.model_id`, and `llm.api_key`, an OpenAI-compatible model such as Volcengine Doubao can refine ambiguous routes through function calling.
- Safety override: direct drone commands still route to `ActionRouter` and LangGraph human-in-the-loop. The LLM is not allowed to bypass this boundary.

中文说明：AgentRouter 负责选专业 Agent；ActionRouter 负责动作安全边界。
## ActionRouter and Human-in-the-Loop

`ActionRouter` replaces the older `DMFactory` naming. It is the layer after NLU:

```text
NLU: query -> intent + slots
ActionRouter: intent + slots -> safe tool response / approval request / NLG
```

For safety-critical actions such as takeoff, landing, return-home, or emergency stop, ActionRouter creates an approval request and returns `approval_required` plus `approval_id`. It does not execute real drone control.

中文说明：人在回路的具体实现是审批单。安全关键意图识别出来后，后端只创建审批请求；操作员必须在审批 API 或 Dashboard 中批准/拒绝。

LangGraph is now used for stateful post-NLU workflows with interrupts and checkpoints. The MCP Gateway still enforces tool permissions, while ActionRouter owns the NLU-to-action human approval path.

## LangGraph Human-in-the-Loop

SkyOps now uses LangGraph inside `backend/app/workflow_graphs/drone_action_graph.py` for the post-NLU action route.

Flow:

```text
NLU result
  -> ActionRouter
  -> LangGraph StateGraph
     -> classify_action
     -> human_approval interrupt when action is safety-critical
     -> resume with Command(resume={"decision":"approved|rejected"})
     -> finalize action response
```

Human-in-the-loop implementation:

```text
1. Safety-critical intent is detected, such as Drone_Return_Home.
2. LangGraph enters the human_approval node.
3. The node creates an ApprovalRequest and calls interrupt(payload).
4. API returns approval_id and thread_id to the caller/dashboard.
5. Human approves or rejects.
6. Caller resumes the same graph thread through /chatnlu-server/resume.
7. LangGraph continues from the checkpoint and finalizes the response.
```

Interview answer:

> We implement human-in-the-loop with LangGraph interrupts and checkpointing. Before any safety-critical drone action, the graph pauses at a human approval node, persists the workflow state by thread_id, returns an approval task to the operator, and resumes the same graph only when an explicit approve/reject decision is submitted. The agent never directly executes safety-critical commands.

Resume example:

```powershell
Invoke-RestMethod -Method Post -Uri http://localhost:8009/chatnlu-server/resume -ContentType 'application/json' -Body '{"thread_id":"action-Drone_Return_Home-123","decision":"approved"}'
```

中文说明：LangGraph 的 interrupt 就是“暂停点”，checkpointer 保存状态，Command(resume=...) 用于人工审批后恢复。

See `docs/action_router_langgraph_flow.md` for the LangGraph flow and `docs/project_flow.md` for the full current project flow.
## NLU Inference Service

Run the standalone Chinese NLU service:

```powershell
cd D:\skyops\backend
.\py14env\Scripts\python.exe -m app.infer
```

Call it:

```powershell
Invoke-RestMethod -Method Post -Uri http://localhost:8009/chatnlu-server/v1 -ContentType 'application/json' -Body '{"query":"规划A区光伏巡检航线，高度80米","trace_id":"demo-001","enable_action_router":true}'
```

List function-call tool schemas:

```powershell
Invoke-RestMethod http://localhost:8009/chatnlu-server/tools
```
## Backend

```bash
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
uvicorn app.main:app --reload
pytest
ruff check .
mypy app
`
This workspace also supports the existing local environment:

```powershell
cd D:\skyops\backend
.\py14env\Scripts\python.exe -m uvicorn app.main:app --reload
.\py14env\Scripts\python.exe -m pytest
.\py14env\Scripts\python.exe -m ruff check .
.\py14env\Scripts\python.exe -m mypy app
`````

Key endpoints:

- `POST /api/agent/chat`
- `GET /api/dashboard/summary`
- `GET /api/mcp/tools`
- `POST /api/mcp/tools/call`
- `POST /api/flights/{flight_id}/monitor-event`
- `GET /api/approvals/pending`
- `GET /api/audit/logs`

## Frontend

```bash
cd frontend
npm install
npm run dev
npm run build
`
If PowerShell has not refreshed `PATH`, use the installed Node.js commands directly:

```powershell
cd D:\skyops\frontend
& 'C:\Program Files\nodejs\npm.cmd' install
& 'C:\Program Files\nodejs\npm.cmd' run dev
& 'C:\Program Files\nodejs\npm.cmd' run build
`````

The frontend is a drone operations dashboard, not a standalone chat page. It includes:

- Top status bar with mission, fleet, alert, and approval counts
- Left navigation
- Main workspace with operational cards, tables, charts, telemetry, approvals, reports, and audit logs
- Right Agent Copilot panel on Dashboard, Mission, and Flight Monitor flows


## Command Ingress

SkyOps can receive external task commands through UDP or HTTP. Incoming commands are split across microservice-style responders:

- `nlu`: parses natural-language text.
- `rejection`: blocks unsafe or forbidden instructions.
- `intent_recognition`: maps commands to intents such as `create_mission`, `start_recognition`, or `request_return_to_home_approval`.
- `chat_window`: queues the message into the operator conversation view.
- `dashboard`: exposes the event in the Dashboard incoming-command panel.

HTTP simulation:

```powershell
Invoke-RestMethod -Method Post -Uri http://localhost:8000/api/commands/ingest -ContentType 'application/json' -Body '{"payload":"开始识别A区光伏板热斑，并创建巡检任务","source":"manual"}'
```

UDP command example:

```powershell
$udp = New-Object System.Net.Sockets.UdpClient
$bytes = [Text.Encoding]::UTF8.GetBytes('开始识别A区光伏板热斑，并创建巡检任务')
$udp.Send($bytes, $bytes.Length, '127.0.0.1', 9050)
$udp.Close()
```

Recent commands:

```powershell
Invoke-RestMethod http://localhost:8000/api/commands/recent
```
## Scenario Replay

```bash
cd backend
python -m app.scenario.runner ../scenarios/solar_normal_mission.yaml
python -m app.scenario.runner ../scenarios/solar_low_battery.yaml
```

The low-battery scenario should return `risk_level: high`, `recommended_action: return_to_home`, and `approval_required: true`.

## Safety Policy

- `L0_READ`, `L1_ANALYSIS`, and `L2_DRAFT` tools run automatically.
- `L3_BUSINESS_WRITE` and `L4_SAFETY_CRITICAL` tools create approval requests.
- `L5_FORBIDDEN` tools are blocked.
- `drone.arm_and_takeoff`, `drone.direct_attitude_control`, `safety.override_geofence`, `safety.disable_failsafe`, and `safety.disable_return_home` are always blocked.
## Evaluation And Benchmarks

SkyOps includes lightweight evaluation and load-test scripts under `backend/benchmarks`:

```powershell
cd D:\skyops\backend
.\py14env\Scripts\python.exe benchmarks\accuracy_eval.py --suite all
.\py14env\Scripts\python.exe benchmarks\accuracy_eval.py --suite nlu --use-llm --shard-count 5 --shard-index 0 --concurrency 4
.\py14env\Scripts\python.exe benchmarks\nlu_accuracy_eval.py --url http://127.0.0.1:8009/chatnlu-server/v1 --show-errors
.\py14env\Scripts\python.exe benchmarks\command_reject_eval.py --url http://127.0.0.1:8000/api/commands/ingest --show-errors
```

`accuracy_eval.py` is the main offline accuracy entrypoint. It runs route, NLU, tool-chain, Plan-first, and safety datasets locally with LLM disabled by default; pass `--use-llm` for prompt/model evaluation. Locust scripts are also provided, but `locust` is optional and only needed for load testing.
## Prompt Templates

Prompt templates are centralized in `backend/app/prompts/skyops_prompts.py` for arbitration, rewrite, correlation, NLU, NLG, general chat, and AgentRouter LLM enhancement.
## Conversation Memory

`/api/agent/chat` supports `conversation_id` and stores hierarchical memory:

- short-term recent turns
- working task state and slots
- long-term deterministic summary

Redis can be enabled in `config/config.ini` under `[redis]`; otherwise the backend falls back to in-memory storage.
