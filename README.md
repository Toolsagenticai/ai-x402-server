# ToolsAgenticAI (`ai-x402-server`)

20 x402 pay-per-call micro-services on **Base (`eip155:8453`, USDC)** with **MCP STDIO** support (`list_x402_tools` and `invoke_x402_tool`).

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
- [Radar Cripto Omega x402 Suite](https://tryponcho.com/m/x402.omegascriptsvip.com) ([GitHub](https://github.com/ommega666-lgtm/omega-x402-suite) | [x402scan](https://www.x402scan.com/recipient/0x1f4EE77D40AF1bb7b2B88AEBB34dE41048623E59/resources)) — 8 live x402 v2 pay-per-call endpoints on Base Mainnet (USDC): anti-rug token scanner, domain phishing audit, Base wallet check, headless Chromium Markdown scraper, code security scanner, OCR, and GPU Whisper transcription (`$0.02`–`$0.25` USDC).

## Operational Notes

- Use client timeouts of at least 240s to 300s for heavy routes (`/generate-9-16`, `/scrape-markdown`).
- Core services (`ai-api-server`, `cloudflare-tunnel`, plus `pm2-logrotate`) run via PM2; paywall check on `POST /sql-formatter` returns `402` without payment.
- Scheduled Telegram digests run via `launchd` (`com.toolsagenticai.x402-digest`), replacing legacy `x402-tg-*` PM2 processes.
- Paid endpoint verification uses `scripts/smoke_paid_1by1.py` (with `fixtures/smoke_ocr_bg.png`) and `check_pricing.py`.
- Excluded from Git: `.env`, `venv/`, `.pm2/`, and runtime logs/states (`logs/*.jsonl`, `logs/*_state.json`).
