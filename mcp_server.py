from __future__ import annotations

import json
import os
from typing import Any

from server import TOOL_ENDPOINTS, call_x402_tool

BASE_URL = os.getenv("X402_API_BASE_URL", "http://127.0.0.1:8000").rstrip("/")

def _build_stdio_server() -> None:
    from mcp.server.mcpserver import MCPServer

    mcp = MCPServer("Toolsagenticai")

    @mcp.tool()
    def list_x402_tools() -> dict[str, Any]:
        """List all 21 x402 API endpoints exposed by ai-api-server."""
        return {"base_url": BASE_URL, "tools": TOOL_ENDPOINTS}

    @mcp.tool()
    async def invoke_x402_tool(
        tool_name: str,
        payload_json: str = "{}",
        file_path: str | None = None,
        payment_signature: str | None = None,
    ) -> dict[str, Any]:
        """Invoke one of the 21 x402 tools with anti-retry 402/422 error mapping."""
        payload = json.loads(payload_json) if payload_json else {}
        return await call_x402_tool(
            tool_name=tool_name,
            payload=payload,
            file_path=file_path,
            payment_signature=payment_signature,
        )

    mcp.run(transport="stdio")


if __name__ == "__main__":
    import asyncio
    import sys

    if "--smoke" in sys.argv:
        out = asyncio.run(call_x402_tool("sql_formatter", {"sql": "select 1"}))
        print(json.dumps(out, indent=2))
    else:
        _build_stdio_server()
