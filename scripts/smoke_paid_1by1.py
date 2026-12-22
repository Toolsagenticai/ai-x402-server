import argparse, asyncio, base64, json, os, time
from datetime import datetime, timezone
from pathlib import Path

import httpx
from eth_account import Account
from x402.client import x402Client
from x402.http.clients.httpx import x402HttpxClient
from x402.mechanisms.evm.exact import ExactEvmClientScheme

PAYLOADS = {
    "/scrape-markdown": {"url": "https://example.com"},
    "/token-security": {"contract_code": "pragma solidity ^0.8.20; contract T { uint256 public x; }"},
    "/generate-9-16": {"prompt": "minimalist dark blue emblem, smoke test"},
    "/ocr-extract": {"image_base64": None},
    "/social-pack": {"topic": "smoke test", "platform": "shorts", "tone": "punchy", "lang": "id"},
    "/media-crop-pack": {"image_base64": None, "ratio": "9:16", "max_side": 1080},
    "/hook-generator": {"topic": "smoke test", "count": 3},
    "/text-summarize": {"text": "Short smoke test paragraph for summarization.", "max_bullets": 3},
    "/json-schema-repair": {"raw": "{topic: 'smoke test'}"},
    "/seo-meta-pack": {"topic": "smoke test"},
    "/script-outline": {"topic": "smoke test", "duration_sec": 30},
    "/prompt-optimizer": {"prompt": "vertical neon city thumbnail"},
    "/caption-translator": {"text": "Halo dunia", "target_lang": "en", "tone": "natural"},
    "/scene-prompt-3d": {"subject": "glass cube", "style": "cycles"},
    "/sfx-brief": {"scene": "whoosh transition", "duration_sec": 3},
    "/regex-extract": {"text": "order #12345", "pattern": r"#\d+"},
    "/cron-explain": {"expr": "0 * * * *"},
    "/sql-formatter": {"sql": "select id,name from users where active=1"},
    "/markdown-table": {"rows": [["tool", "status"], ["sql", "ok"]]},
}

MULTIPART_TOOLS = {"/remove-bg"}

def load_png_bytes(fixture_path: str) -> bytes:
    p = Path(fixture_path)
    if p.exists():
        return p.read_bytes()
    return base64.b64decode(
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+ip1sAAAAASUVORK5CYII="
    )

def resolve_private_key() -> str:
    env_file = Path(".env")
    env_vals = {}
    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            env_vals[k.strip()] = v.strip().strip('"').strip("'")
    for name in ("TEST_PRIVATE_KEY", "X402_PRIVATE_KEY", "PAYER_PRIVATE_KEY", "EVM_PRIVATE_KEY", "PRIVATE_KEY"):
        val = (os.getenv(name) or env_vals.get(name) or "").strip()
        if val:
            return val
    raise RuntimeError("Set TEST_PRIVATE_KEY (atau X402_PRIVATE_KEY) di env atau .env sebelum --execute-paid.")

async def run_async(args):
    spec = json.loads(Path(args.openapi).read_text(encoding="utf-8"))
    skip = {"/", "/health", "/openapi.json", "/docs", "/docs/oauth2-redirect", "/redoc"}
    tools = []
    for path, methods in sorted(spec.get("paths", {}).items()):
        if path in skip:
            continue
        for m in methods.keys():
            if m.lower() in ("post", "get"):
                tools.append((m.upper(), path))
    if args.only:
        allow = {x.strip() for x in args.only.split(",") if x.strip()}
        tools = [(m, p) for (m, p) in tools if p in allow]

    plan = [(m, p, i) for (m, p) in tools for i in range(1, args.repeats + 1)]
    print(f"Planned calls: {len(plan)} ({len(tools)} tools x {args.repeats}, interval={args.sleep_s}s)")
    for m, p, i in plan:
        mode = "MULTIPART" if p in MULTIPART_TOOLS else m
        print(f"  [{i}/{args.repeats}] {mode:9} {p}")

    if not args.execute_paid:
        print("Dry-run only. Gunakan --execute-paid dengan ./venv/bin/python.")
        return

    pk = resolve_private_key()
    account = Account.from_key(pk)
    client = x402Client()
    client.register("eip155:8453", ExactEvmClientScheme(account))

    raw_png = load_png_bytes(args.fixture)
    b64_png = base64.b64encode(raw_png).decode("ascii")
    out_path = Path("logs/smoke_test_results.jsonl")

    async with x402HttpxClient(client, timeout=300.0) as http:
        for idx, (m, p, i) in enumerate(plan):
            t0 = time.monotonic()
            status, err, req_id = None, None, None
            url = f"{args.base_url}{p}"
            try:
                if p in MULTIPART_TOOLS:
                    files = {"file": ("smoke_ocr_bg.png", raw_png, "image/png")}
                    resp = await http.request(m, url, files=files)
                elif m == "POST":
                    payload = dict(PAYLOADS.get(p, {}))
                    if "image_base64" in payload and payload["image_base64"] is None:
                        payload["image_base64"] = b64_png
                    resp = await http.request(m, url, json=payload)
                else:
                    resp = await http.request(m, url)
                status = resp.status_code
                req_id = resp.headers.get("x-request-id")
                if status >= 400:
                    err = f"HTTP {status}"
            except httpx.HTTPError as e:
                err = f"{type(e).__name__}: {e}"
            except Exception as e:
                err = f"{type(e).__name__}: {e}"

            rec = {
                "ts": datetime.now(timezone.utc).isoformat(),
                "method": m, "path": p, "attempt": i,
                "status": status, "latency_s": round(time.monotonic() - t0, 3),
                "request_id": req_id, "error": err,
            }
            with out_path.open("a", encoding="utf-8") as f:
                f.write(json.dumps(rec) + "\n")
            print(f"DONE [{i}/{args.repeats}] {m} {p} -> {status} ({rec['latency_s']}s) err={err}")
            if idx < len(plan) - 1:
                await asyncio.sleep(args.sleep_s)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--openapi", default="/tmp/openapi.json")
    ap.add_argument("--base-url", default="http://127.0.0.1:8000")
    ap.add_argument("--fixture", default="fixtures/smoke_ocr_bg.png")
    ap.add_argument("--repeats", type=int, default=3)
    ap.add_argument("--sleep-s", type=int, default=60)
    ap.add_argument("--only", default="")
    ap.add_argument("--execute-paid", action="store_true")
    args = ap.parse_args()
    asyncio.run(run_async(args))

if __name__ == "__main__":
    main()
