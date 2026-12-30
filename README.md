# ToolsAgenticAI (`ai-x402-server`)

[![Toolsagenticai x402 API on x402-list](https://x402-list.com/badge/toolsagenticai-x402-api.svg)](https://x402-list.com/services/toolsagenticai-x402-api)
[![Listed on mcpservers.org](https://mcpservers.org/badge.svg)](https://mcpservers.org/servers/toolsagenticai/ai-x402-server)
21 x402 pay-per-call micro-services on **Base (`eip155:8453`, USDC)** with **MCP STDIO** support (`list_x402_tools` and `invoke_x402_tool`).

[![Toolsagenticai x402 API on x402-list](https://x402-list.com/badge/toolsagenticai-x402-api.svg)](https://x402-list.com/services/toolsagenticai-x402-api)

[![ai x402 server MCP MCP server – quality and maintenance score on Glama](https://glama.ai/mcp/servers/Toolsagenticai/ai-x402-server/badges/score.svg)](https://glama.ai/mcp/servers/Toolsagenticai/ai-x402-server)

- **Live Landing / Tunnel:** https://toolsagenticai.my.id
- **Payment Protocol:** x402 Exact (`eip155:8453`)
- **Verified Smoke Test:** `POST /sql-formatter` (`$0.005`, `402` -> `200 OK`, `4653.8 ms`)

## MCP STDIO Setup

```json
{
  "mcpServers": {
    "ai-x402": {
      "command": "./venv/bin/python",
      "args": ["mcp_server.py"]
    }
  }
}
```

## Endpoints & Pricing (20 Tools)

- **Multipart (`multipart/form-data` - 3):** `/remove-bg` (`$0.005`), `/ocr-extract` (`$0.01`), `/media-crop-pack` (`$0.008`)
- **JSON (`application/json` - 17):** `/scrape-markdown` (`$0.005`), `/token-security` (`$0.02`), `/generate-9-16` (`$0.06`), `/social-pack` (`$0.015`), `/hook-generator` (`$0.005`), `/text-summarize` (`$0.005`), `/json-schema-repair` (`$0.005`), `/seo-meta-pack` (`$0.005`), `/script-outline` (`$0.008`), `/prompt-optimizer` (`$0.005`), `/caption-translator` (`$0.005`), `/scene-prompt-3d` (`$0.008`), `/sfx-brief` (`$0.005`), `/regex-extract` (`$0.005`), `/cron-explain` (`$0.005`), `/sql-formatter` (`$0.005`), `/markdown-table` (`$0.005`)

## Operational Notes

- Use client timeouts of at least 240s to 300s for heavy routes (`/generate-9-16`, `/scrape-markdown`).
- Core services (`ai-api-server`, `cloudflare-tunnel`, plus `pm2-logrotate`) run via PM2; paywall check on `POST /sql-formatter` returns `402` without payment.
- Scheduled Telegram digests run via `launchd` (`com.toolsagenticai.x402-digest`), replacing legacy `x402-tg-*` PM2 processes.
- Paid endpoint verification uses `scripts/smoke_paid_1by1.py` (with `fixtures/smoke_ocr_bg.png`) and `check_pricing.py`.
- Excluded from Git: `.env`, `venv/`, `.pm2/`, and runtime logs/states (`logs/*.jsonl`, `logs/*_state.json`).

## Base Token Verdict (`/api/v1/base/token-verdict`)

- Network: `eip155:8453` (USDC, `19000` atomic / `$0.019 USDC`, `payTo`: `0x21AF4d445Cc10FaD750CceD0f8B21f6eD4F34c4b`)
- Quick probe: `curl -i -s "https://toolsagenticai.my.id/api/v1/base/token-verdict?address=0x532f27101965dd16442e59d40670faf5ebb142e4&fast=true"`
- CLI runner: `npx agentcash try https://toolsagenticai.my.id`

### Sample Output Shapes (Pre-Settlement Reference)

- **`/api/v1/base/token-verdict` (`$0.019` USDC / `19000` atomic, `eip155:8453`):**

```json
{
  "network": "eip155:8453",
  "address": "0x532f27101965dd16442e59d40670faf5ebb142e4",
  "verdict": "caution",
  "risk_score": 0.0,
  "signals": ["liquidity_check", "holder_concentration"],
  "cached": true
}
```

- **`/token-security` (Base / x402 v2):**

```json
{
  "network": "eip155:8453",
  "contract_verified": true,
  "flags": [],
  "summary": "No critical honeypot or mint-authority signals detected."
}
```

- **`/ocr-extract` (`multipart/form-data`):**

```json
{
  "status": "ok",
  "text": "Extracted document text...",
  "confidence": 0.98
}
```
