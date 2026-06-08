"""
SkyOps detailed comment: Optional stdio MCP client wrapper.

English learning note:
- This mirrors the reference MCPClient but keeps the `mcp` package optional.
- Production agents should still call `MCPGateway`; this client is for later
  external MCP server experiments and local debugging.

中文说明：这是可选 MCP stdio 客户端，主业务仍然通过 MCPGateway 统一做权限和审计。
"""

from __future__ import annotations

from contextlib import AsyncExitStack
from typing import Any


class OptionalMCPClient:
    """Connect to a Python/JS MCP server over stdio when the `mcp` package exists."""

    def __init__(self) -> None:
        self.exit_stack = AsyncExitStack()
        self.session: Any | None = None
        self._stdio: Any | None = None
        self._write: Any | None = None

    async def connect_to_server(self, server_script_path: str) -> list[str]:
        """Start an MCP server script and return available tool names."""

        try:
            from mcp import ClientSession, StdioServerParameters
            from mcp.client.stdio import stdio_client
        except ImportError as exc:
            raise RuntimeError("Optional dependency `mcp` is not installed. Install it before using stdio MCP servers.") from exc

        is_python = server_script_path.endswith(".py")
        is_js = server_script_path.endswith(".js")
        if not (is_python or is_js):
            raise ValueError("MCP server script must be a .py or .js file.")

        import sys

        command = sys.executable if is_python else "node"
        server_params = StdioServerParameters(command=command, args=[server_script_path], env=None)
        self._stdio, self._write = await self.exit_stack.enter_async_context(stdio_client(server_params))
        self.session = await self.exit_stack.enter_async_context(ClientSession(self._stdio, self._write))
        await self.session.initialize()
        response = await self.session.list_tools()
        return [tool.name for tool in response.tools]

    async def execute(self, tool_name: str, arguments: dict[str, Any]) -> str:
        """Execute one tool on the connected MCP server and return text content."""

        if self.session is None:
            raise RuntimeError("MCP client is not connected.")
        result = await self.session.call_tool(tool_name, arguments)
        return result.content[0].text if result.content else ""

    async def cleanup(self) -> None:
        """Close subprocess and stdio resources."""

        await self.exit_stack.aclose()