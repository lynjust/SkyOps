# SkyOps Agent Coding Notes

- Keep the product dashboard-first. Do not turn the UI into a full-screen chat app.
- Do not add real drone control in the MVP.
- All drone-facing behavior must go through Mock MCP tools or future adapter interfaces.
- Safety-critical commands must create approval requests.
- Forbidden commands must return `blocked` and write audit logs.
