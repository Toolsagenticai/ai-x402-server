import argparse, asyncio, csv, json, os, random, time
from datetime import datetime, timezone
from pathlib import Path

BASE_URL = "https://toolsagenticai.my.id"
NETWORK = "eip155:8453"
ENDPOINT_COSTS = {
    "/media-crop-pack": 0.008,
    "/social-pack": 0.015,
    "/ocr-extract": 0.01,
    "/scrape-markdown": 0.005,
    "/remove-bg": 0.005,
    "/token-security": 0.02,
    "/generate-9-16": 0.06,
}
SAMPLE_TOPICS = ["Otomatisasi n8n untuk kreator", "Workflow AI hemat token", "Batch crop aset Shorts"]
SAMPLE_URLS = ["https://example.com", "https://httpbin.org/html", "https://docs.python.org/3/"]
SAMPLE_CONTRACTS = [
    "pragma solidity ^0.8.20; contract T { mapping(address=>uint256) public bal; function mint(address to, uint256 a) external { bal[to]+=a; } }",
    "pragma solidity ^0.8.20; contract Safe { uint256 public totalSupply; function transfer(address, uint256) external returns (bool) { return true; } }",
]
SAMPLE_PROMPTS = [
    "cinematic dark blue Nusantara djong ship at night, volumetric lighting, vertical 9:16",
    "minimalist editorial studio product shot, gold rim light, vertical 9:16",
    "cyberpunk rain street reflections, neon cyan and amber, vertical 9:16",
]

def make_sample_png_bytes():
    return b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc```\x00\x00\x00\x04\x00\x01\xf6\x178U\x00\x00\x00\x00IEND\xaeB`\x82"

def pick_endpoint(remaining_budget, weights):
    affordable = [ep for ep, cost in ENDPOINT_COSTS.items() if cost <= remaining_budget]
    return random.choices(affordable, weights=[weights[ep] for ep in affordable], k=1)[0] if affordable else None

def build_x402_client(timeout_s: float):
    priv_key = os.getenv("TEST_WALLET_KEY", "").strip()
    if not priv_key:
        raise RuntimeError("TEST_WALLET_KEY belum di-export di sesi Terminal ini.")
    from eth_account import Account
    from x402 import x402Client
    from x402.http.clients.httpx import x402HttpxClient
    from x402.mechanisms.evm.exact import ExactEvmClientScheme
    signer = Account.from_key(priv_key)
    scheme = ExactEvmClientScheme(signer)
    client = x402Client()
    if hasattr(client, "register"):
        client.register(NETWORK, scheme)
    elif hasattr(client, "register_scheme"):
        client.register_scheme(NETWORK, scheme)
    return x402HttpxClient(client, timeout=timeout_s)

async def run_simulation(args):
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    jsonl_path = out_dir / f"sim_log_{stamp}.jsonl"
    csv_path = out_dir / f"sim_summary_{stamp}.csv"
    weights = {
        "/scrape-markdown": 0.35,
        "/remove-bg": 0.25,
        "/token-security": 0.2,
        "/generate-9-16": 0.2,
        "/ocr-extract": 0.15,
        "/social-pack": 0.15,
        "/media-crop-pack": 0.15,
    }
    budget_left, deadline = args.budget, time.monotonic() + (args.hours * 3600)
    stats = {ep: {"ok": 0, "payment_req": 0, "err": 0, "lat_sum": 0.0, "spent": 0.0} for ep in ENDPOINT_COSTS}
    png_bytes = make_sample_png_bytes()
    stop_event = asyncio.Event()
    client = build_x402_client(args.read_timeout)

    async def worker(worker_id):
        nonlocal budget_left
        while not stop_event.is_set():
            if time.monotonic() >= deadline:
                stop_event.set()
                break
            ep = pick_endpoint(budget_left, weights)
            if not ep:
                stop_event.set()
                break
            cost = ENDPOINT_COSTS[ep]
            budget_left = round(budget_left - cost, 6)
            t0 = time.monotonic()
            status = None
            err_msg = None
            try:
                if ep == "/scrape-markdown":
                    resp = await client.post(f"{BASE_URL}{ep}", json={"url": random.choice(SAMPLE_URLS)})
                elif ep == "/remove-bg":
                    resp = await client.post(f"{BASE_URL}{ep}", files={"file": ("test.png", png_bytes, "image/png")})
                elif ep == "/token-security":
                    resp = await client.post(f"{BASE_URL}{ep}", json={"contract_code": random.choice(SAMPLE_CONTRACTS)})
                elif ep == "/ocr-extract":
                    resp = await client.post(f"{BASE_URL}{ep}", files={"file": ("test.png", png_bytes, "image/png")})
                elif ep == "/social-pack":
                    resp = await client.post(f"{BASE_URL}{ep}", json={"topic": random.choice(SAMPLE_TOPICS), "platform": "shorts"})
                elif ep == "/media-crop-pack":
                    resp = await client.post(f"{BASE_URL}{ep}", files={"file": ("test.png", png_bytes, "image/png")}, data={"ratio": "9:16", "max_side": "1080"})
                else:
                    resp = await client.post(f"{BASE_URL}{ep}", json={"prompt": random.choice(SAMPLE_PROMPTS)})
                status = resp.status_code
                dt = time.monotonic() - t0
                stats[ep]["lat_sum"] += dt
                if 200 <= status < 300:
                    stats[ep]["ok"] += 1
                    stats[ep]["spent"] = round(stats[ep]["spent"] + cost, 6)
                elif status == 402:
                    stats[ep]["payment_req"] += 1
                    budget_left = round(budget_left + cost, 6)
                else:
                    stats[ep]["err"] += 1
                    budget_left = round(budget_left + cost, 6)
            except Exception as exc:
                dt = time.monotonic() - t0
                err_msg = str(exc)
                stats[ep]["lat_sum"] += dt
                stats[ep]["err"] += 1
                budget_left = round(budget_left + cost, 6)
            with jsonl_path.open("a", encoding="utf-8") as f:
                f.write(json.dumps({
                    "ts": datetime.now(timezone.utc).isoformat(),
                    "worker": worker_id,
                    "endpoint": ep,
                    "status": status,
                    "latency_s": round(dt, 3),
                    "error": err_msg,
                }) + "\n")
            await asyncio.sleep(random.uniform(3.0, 45.0))

    try:
        await asyncio.gather(*[asyncio.create_task(worker(i)) for i in range(args.concurrency)])
    finally:
        await client.aclose()

    with csv_path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["endpoint", "ok", "402", "errors", "avg_latency_s", "spent_usd"])
        for ep, s in stats.items():
            t = s["ok"] + s["payment_req"] + s["err"]
            w.writerow([ep, s["ok"], s["payment_req"], s["err"], round(s["lat_sum"] / t, 3) if t else 0.0, round(s["spent"], 4)])

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--budget", type=float, default=5.07)
    p.add_argument("--hours", type=float, default=8.0)
    p.add_argument("--concurrency", type=int, default=2)
    p.add_argument("--read-timeout", type=float, default=180.0)
    p.add_argument("--out-dir", type=str, default="/Users/dandiprayogi/ai-x402-server/_test_outputs")
    asyncio.run(run_simulation(p.parse_args()))
