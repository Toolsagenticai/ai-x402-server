# ai-x402-server Client Examples (Base eip155:8453)

- Base URL: https://toolsagenticai.my.id
- Payment settlement target: 0x21AF4d445Cc10FaD750CceD0f8B21f6eD4F34c4b
- Unpaid requests return 402 Payment Required.

## 1. JSON Endpoint Example (/sql-formatter)
- Use httpx + x402Client with eip155:8453 scheme and timeout=60.0 (send JSON body such as {"sql": "select 1"}).

## 2. Multipart Endpoint Note (/remove-bg, /ocr-extract, /media-crop-pack)
- Send files as multipart/form-data (do not force Content-Type: application/json).
- Set client timeout to 240.0-300.0 seconds to avoid timeouts during heavy processing.
