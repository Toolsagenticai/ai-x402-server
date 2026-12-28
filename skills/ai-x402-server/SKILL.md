---
name: Toolsagenticai-x402-server
description: Pay-per-call USDC API and MCP endpoints on Base (eip155:8453) via the x402 protocol at https://toolsagenticai.my.id.
---

# Toolsagenticai-x402-server

Use **Toolsagenticai-x402-server** when an AI agent or client needs pay-per-call USDC endpoints (`eip155:8453` / Base) exposed through HTTP and MCP via `https://toolsagenticai.my.id`.

## Base & Protocol Details

- **Base URL**: `https://toolsagenticai.my.id`
- **Network**: Base (`eip155:8453`)
- **Payment Rail**: x402 (`402 Payment Required` challenge/settlement with USDC)
- **Repository**: `https://github.com/Toolsagenticai/ai-x402-server`
- **Catalog Scope**: 21+ endpoints across API and MCP workflows

## Core / Flagship Endpoints

1. **`/api/v1/base/token-verdict`** (GET / POST)
   - Reference pricing in docs: `$0.019` USDC (`19000` atomic units on `eip155:8453`).
   - Purpose: Token risk verdict and market/holder signals on Base.
2. **`/token-security`** (x402 v2 on Base)
   - Purpose: Contract verification status, security flags, and summary checks.
3. **`/ocr-extract`** (`multipart/form-data`)
   - Purpose: Document/image text extraction with confidence score.

## Sample Output Shapes (Pre-Settlement Reference)

### `/api/v1/base/token-verdict`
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

### `/token-security`
```json
{
  "network": "eip155:8453",
  "contract_verified": true,
  "flags": [],
  "summary": "No critical honeypot or mint-authority signals detected."
}
```

### `/ocr-extract`
```json
{
  "status": "ok",
  "text": "Extracted document text...",
  "confidence": 0.98
}
```

## Client & Agent Usage Notes

- **Interactive probe**: Test discovery/flow with `npx agentcash try https://toolsagenticai.my.id`.
- **Multipart uploads**: File-based routes such as `/ocr-extract` require `multipart/form-data`.
- **Timeouts**: Configure client timeouts to **240–300s** for heavier processing or file-backed requests.
- **Payment flow**: Expect `402 Payment Required` with x402 payment requirements prior to signed USDC settlement.
- **Safety**: Do not embed private keys, API secrets, or internal filesystem paths in requests or logs.
