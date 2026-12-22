import asyncio
import json
import os
import time
from pathlib import Path

from eth_account import Account
from x402.client import x402Client
from x402.http.clients.httpx import x402HttpxClient
from x402.mechanisms.evm.exact import ExactEvmClientScheme

BASE = "http://127.0.0.1:8000"
LOG_PATH = Path("sequential_paid_test.jsonl")

# Opsi 1 (lebih aman): lewat env TEST_PRIVATE_KEY saat run.
# Opsi 2: tempel private key wallet uji coba di string bawah jika mau langsung.
TEST_PRIVATE_KEY = ""  # <-- TEMPEL PRIVATE KEY WALLET UJI COBA DI SINI (0x...)

PNG_1X1_B64 = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
IMG_PAYLOAD = {"image_base64": PNG_1X1_B64}

CASES = [
    ("scrape-markdown", {"url": "https://example.com"}),
    ("remove-bg", IMG_PAYLOAD),
    ("token-security", {"contract_code": "x"}),
    ("generate-9-16", {"prompt": "tes"}),
    ("ocr-extract", IMG_PAYLOAD),
    ("social-pack", {"topic": "tes"}),
    ("media-crop-pack", IMG_PAYLOAD),
    ("hook-generator", {"topic": "tes"}),
    ("text-summarize", {"text": "tes singkat"}),
    ("json-schema-repair", {"raw": "{bad}"}),
    ("seo-meta-pack", {"topic": "tes seo"}),
    ("script-outline", {"topic": "tes video", "duration_sec": 60}),
    ("prompt-optimizer", {"prompt": "buat ringkas"}),
    ("caption-translator", {"text": "halo", "target_lang": "en", "tone": "natural"}),
    ("scene-prompt-3d", {"subject": "kubus", "style": "cycles"}),
    ("sfx-brief", {"scene": "hujan", "duration_sec": 5}),
    ("regex-extract", {"text": "a1 b2", "pattern": r"[a-z]\d"}),
    ("cron-explain", {"expr": "0 * * * *"}),
    ("sql-formatter", {"sql": "select id from users where active=1"}),
    ("markdown-table", {"rows": [["col1", "col2"], ["a", "b"]]}),
]


async def run_all() -> None:
    pk = (os.environ.get("TEST_PRIVATE_KEY") or TEST_PRIVATE_KEY).strip()
    if not pk:
        raise SystemExit("Isi TEST_PRIVATE_KEY di env atau di variabel TEST_PRIVATE_KEY.")

    account = Account.from_key(pk)
    print(f"Wallet uji coba: {account.address}")
    confirm = input("Lanjut uji 20 tool 1-per-1 dengan pembayaran REAL? [yes/NO]: ").strip()
    if confirm != "yes":
        raise SystemExit("Dibatalkan.")

    client = x402Client()
    client.register("eip155:8453", ExactEvmClientScheme(account))

    with LOG_PATH.open("w", encoding="utf-8") as log:
        async with x402HttpxClient(client, timeout=240.0) as http:
            for i, (name, payload) in enumerate(CASES, 1):
                t0 = time.perf_counter()
                try:
                    resp = await http.post(f"{BASE}/{name}", json=payload)
                    status = resp.status_code
                    body = resp.text[:180]
                except Exception as exc:
                    status = "ERR"
                    body = repr(exc)[:180]
                ms = round((time.perf_counter() - t0) * 1000, 1)
                row = {"idx": i, "tool": name, "status": status, "ms": ms, "body": body}
                log.write(json.dumps(row) + "\n")
                print(f"[{i:02d}/20] {name}: {status} ({ms} ms) | {body}")
                await asyncio.sleep(1.0)

    print(f"Selesai. Log tersimpan di {LOG_PATH}")


if __name__ == "__main__":
    asyncio.run(run_all())
