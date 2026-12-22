from __future__ import annotations

import base64
import json
import os
from pathlib import Path
from typing import Any

import httpx

BASE_URL = os.getenv("X402_API_BASE_URL", "http://127.0.0.1:8000").rstrip("/")
TIMEOUT_S = float(os.getenv("X402_MCP_TIMEOUT_S", "300"))

TOOL_ENDPOINTS: dict[str, dict[str, Any]] = {
    "sql_formatter": {"path": "/sql-formatter", "kind": "json"},
    "json_schema_repair": {"path": "/json-schema-repair", "kind": "json"},
    "markdown_table": {"path": "/markdown-table", "kind": "json"},
    "regex_extract": {"path": "/regex-extract", "kind": "json"},
    "cron_explain": {"path": "/cron-explain", "kind": "json"},
    "text_summarize": {"path": "/text-summarize", "kind": "json"},
    "prompt_optimizer": {"path": "/prompt-optimizer", "kind": "json"},
    "caption_translator": {"path": "/caption-translator", "kind": "json"},
    "hook_generator": {"path": "/hook-generator", "kind": "json"},
    "script_outline": {"path": "/script-outline", "kind": "json"},
    "seo_meta_pack": {"path": "/seo-meta-pack", "kind": "json"},
    "social_pack": {"path": "/social-pack", "kind": "json"},
    "sfx_brief": {"path": "/sfx-brief", "kind": "json"},
    "scene_prompt_3d": {"path": "/scene-prompt-3d", "kind": "json"},
    "scrape_markdown": {"path": "/scrape-markdown", "kind": "json"},
    "ocr_extract": {"path": "/ocr-extract", "kind": "multipart"},
    "media_crop_pack": {"path": "/media-crop-pack", "kind": "multipart"},
    "token_security": {"path": "/token-security", "kind": "json"},
    "remove_bg": {"path": "/remove-bg", "kind": "multipart"},
    "generate_9_16": {"path": "/generate-9-16", "kind": "json"},
}


def _decode_payment_required(header_val: str | None) -> Any:
    if not header_val:
        return None
    try:
        padded = header_val + "=" * (-len(header_val) % 4)
        raw = base64.b64decode(padded).decode("utf-8", errors="replace")
        return json.loads(raw)
    except Exception:
        return header_val


async def call_x402_tool(
    tool_name: str,
    payload: dict[str, Any] | None = None,
    file_path: str | None = None,
    payment_signature: str | None = None,
) -> dict[str, Any]:
    spec = TOOL_ENDPOINTS.get(tool_name)
    if not spec:
        return {"ok": False, "retryable": False, "error": f"Unknown tool: {tool_name}"}

    headers: dict[str, str] = {}
    if payment_signature:
        headers["PAYMENT-SIGNATURE"] = payment_signature
        headers["X-PAYMENT"] = payment_signature

    url = f"{BASE_URL}{spec['path']}"
    async with httpx.AsyncClient(timeout=TIMEOUT_S) as client:
        if spec["kind"] == "multipart":
            if not file_path or not Path(file_path).is_file():
                return {
                    "ok": False,
                    "status_code": 422,
                    "retryable": False,
                    "error": "Valid local file_path is required for multipart tool",
                }
            p = Path(file_path)
            files = {"file": (p.name, p.read_bytes(), "application/octet-stream")}
            data = {k: str(v) for k, v in (payload or {}).items()}
            resp = await client.post(url, headers=headers, data=data, files=files)
        else:
            resp = await client.post(url, headers=headers, json=payload or {})

    meta = {
        "request_id": resp.headers.get("x-request-id"),
        "path": spec["path"],
    }

    if resp.status_code == 402:
        return {
            "ok": False,
            "status_code": 402,
            "retryable": False,
            "requires_payment": True,
            "meta": meta,
            "payment_required": _decode_payment_required(resp.headers.get("payment-required")),
        }

    if resp.status_code in (400, 422):
        return {
            "ok": False,
            "status_code": resp.status_code,
            "retryable": False,
            "meta": meta,
            "error": resp.text[:1000],
        }

    if resp.status_code >= 500 or resp.status_code == 429:
        return {
            "ok": False,
            "status_code": resp.status_code,
            "retryable": True,
            "meta": meta,
            "error": resp.text[:1000],
        }

    content_type = resp.headers.get("content-type", "")
    if "application/json" in content_type:
        body: Any = resp.json()
    else:
        body = {
            "base64_bytes": base64.b64encode(resp.content).decode("ascii"),
            "content_type": content_type,
        }

    return {
        "ok": True,
        "status_code": resp.status_code,
        "meta": meta,
        "result": body,
    }


def _build_stdio_server() -> None:
    from mcp.server.mcpserver import MCPServer

    mcp = MCPServer("ai-x402-server")

    @mcp.tool()
    def list_x402_tools() -> dict[str, Any]:
        """List all 20 x402 API endpoints exposed by ai-api-server."""
        return {"base_url": BASE_URL, "tools": TOOL_ENDPOINTS}

    @mcp.tool()
    async def invoke_x402_tool(
        tool_name: str,
        payload_json: str = "{}",
        file_path: str | None = None,
        payment_signature: str | None = None,
    ) -> dict[str, Any]:
        """Invoke one of the 20 x402 tools with anti-retry 402/422 error mapping."""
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
