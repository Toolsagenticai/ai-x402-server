#!/bin/zsh
set -euo pipefail
cd /Users/dandiprayogi/ai-x402-server
set -a
[ -f .env ] && source .env
set +a

./venv/bin/python - <<'PY'
import json
import os
import subprocess
import time
import urllib.request
from pathlib import Path

COOLDOWN_SEC = 900
state_path = Path("logs/tg_critical_state.json")
state = json.loads(state_path.read_text(encoding="utf-8")) if state_path.is_file() else {}
now = time.time()

def count_lines(p: Path) -> int:
    if not p.is_file():
        return 0
    return sum(1 for _ in p.open("r", encoding="utf-8", errors="ignore"))

cur_failed = count_lines(Path("logs/failed_charges.jsonl"))
cur_flux = count_lines(Path("logs/flux_errors.jsonl"))
prev_failed = int(state.get("failed_lines", cur_failed))
prev_flux = int(state.get("flux_lines", cur_flux))
delta_failed = max(0, cur_failed - prev_failed)
delta_flux = max(0, cur_flux - prev_flux)

issues = []
if delta_failed > 0:
    issues.append(f"failed_charges +{delta_failed} (total {cur_failed})")
if delta_flux > 0:
    issues.append(f"flux_errors +{delta_flux} (total {cur_flux})")

try:
    with urllib.request.urlopen("http://127.0.0.1:8000/openapi.json", timeout=5) as r:
        if r.status != 200:
            issues.append(f"API /openapi.json HTTP {r.status}")
except Exception as e:
    issues.append(f"API /openapi.json DOWN ({e})")

try:
    out = subprocess.check_output(["pm2", "jlist"], text=True, stderr=subprocess.DEVNULL)
    procs = json.loads(out)
    for p in procs:
        name = p.get("name", "")
        if name in {"ai-api-server", "cloudflare-tunnel"}:
            status = p.get("pm2_env", {}).get("status")
            if status != "online":
                issues.append(f"PM2 {name} status={status}")
except Exception:
    pass

fingerprint = "|".join(issues)
last_fp = state.get("last_fp", "")
last_sent = float(state.get("last_sent", 0))

if issues and (fingerprint != last_fp or (now - last_sent) >= COOLDOWN_SEC):
    token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.getenv("TELEGRAM_CHAT_ID", "").strip()
    if token and chat_id:
        msg = "[CRITICAL x402 ALERT]\n" + "\n".join(f"- {x}" for x in issues)
        payload = json.dumps({
            "chat_id": chat_id,
            "text": msg,
            "disable_web_page_preview": True,
        }).encode("utf-8")
        req = urllib.request.Request(
            f"https://api.telegram.org/bot{token}/sendMessage",
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=15) as resp:
            if 200 <= resp.status < 300:
                state["last_fp"] = fingerprint
                state["last_sent"] = now
                print("critical_sent: True")

state["failed_lines"] = cur_failed
state["flux_lines"] = cur_flux
state_path.write_text(json.dumps(state, indent=2), encoding="utf-8")
PY
