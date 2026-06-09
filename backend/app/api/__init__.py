"""FastAPI route package for SkyOps.

English interview note:
- The ``app.api`` package is the HTTP boundary of the backend.
- Route modules should stay thin: validate/shape HTTP input, call an agent,
  service, repository, or MCP gateway, then return dashboard-ready JSON.
- Safety policy does not live in HTTP handlers. Drone-facing behavior is still
  enforced by ActionRouter, MCP gateway permission levels, approvals, and audit.

中文说明：
- ``app.api`` 是后端 HTTP 边界层。
- 路由函数保持轻量，只负责接收请求、调用业务层、返回结构化 JSON。
- 安全策略不写在 API 层里；无人机相关动作仍由 ActionRouter/MCP/审批/审计统一控制。
"""

