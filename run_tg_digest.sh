#!/bin/zsh
set -euo pipefail
cd /Users/dandiprayogi/ai-x402-server
set -a
[ -f .env ] && source .env
set +a

./venv/bin/python - <<'PY'
import json
import os
import urllib.request
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

TZ = ZoneInfo("Asia/Jakarta")
now = datetime.now(TZ)
mode = os.getenv("DIGEST_WINDOW", "auto")

if mode == "night" or (mode == "auto" and now.hour < 12):
    start = (now - timedelta(days=1)).replace(hour=23, minute=0, second=0, microsecond=0)
    end = now.replace(hour=7, minute=0, second=0, microsecond=0)
    label = "23:00-07:00 WIB"
else:
    start = now.replace(hour=7, minute=0, second=0, microsecond=0)
    end = now.replace(hour=23, minute=0, second=0, microsecond=0)
    label = "07:00-23:00 WIB"

def parse_ts(val):
    if val is None:
        return None
    if isinstance(val, (int, float)):
        return datetime.fromtimestamp(val, TZ)
    if isinstance(val, str):
        s = val.replace("Z", "+00:00")
        try:
            dt = datetime.fromisoformat(s)
            return dt.astimezone(TZ) if dt.tzinfo else dt.replace(tzinfo=TZ)
        except ValueError:
            return None
    return None

tool_counts = Counter()
status_counts = Counter()
matched_rows = 0

for log_path in [Path("logs/smoke_test_results.jsonl"), Path("logs/request_ledger.jsonl")]:
    if not log_path.is_file():
        continue
    for line in log_path.open("r", encoding="utf-8", errors="ignore"):
        line = line.strip()
        if not line:
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue
        ts = parse_ts(row.get("ts") or row.get("timestamp") or row.get("time"))
        if ts is None or not (start <= ts <= end):
            continue
        matched_rows += 1
        tool = row.get("tool") or row.get("endpoint") or row.get("path") or "unknown"
        status = str(row.get("status") or row.get("status_code") or "n/a")
        tool_counts[tool] += 1
        status_counts[status] += 1

def count_lines(p: Path) -> int:
    if not p.is_file():
        return 0
    return sum(1 for _ in p.open("r", encoding="utf-8", errors="ignore"))

failed_total = count_lines(Path("logs/failed_charges.jsonl"))
flux_total = count_lines(Path("logs/flux_errors.jsonl"))

state_file = Path("logs/tg_digest_state.json")
prev = json.loads(state_file.read_text(encoding="utf-8")) if state_file.is_file() else {}
delta_failed = max(0, failed_total - int(prev.get("failed_total", failed_total)))
delta_flux = max(0, flux_total - int(prev.get("flux_total", flux_total)))

api_code = "ERR"
try:
    with urllib.request.urlopen("http://127.0.0.1:8000/openapi.json", timeout=5) as r:
        api_code = str(r.status)
except Exception:
    api_code = "DOWN"

top_tools = ", ".join(f"{k}({v})" for k, v in tool_counts.most_common(6)) or "tidak ada log terfilter"
status_summary = ", ".join(f"{k}:{v}" for k, v in status_counts.most_common()) or "n/a"

msg = (
    f"[x402 Digest {label}]\n"
    f"API: {api_code} | Rows: {matched_rows}\n"
    f"Status: {status_summary}\n"
    f"Top tools: {top_tools}\n"
    f"Ledger delta: failed +{delta_failed} (tot {failed_total}), flux +{delta_flux} (tot {flux_total})"
)

token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
chat_id = os.getenv("TELEGRAM_CHAT_ID", "").strip()
if token and chat_id:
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
        print("digest_sent:", 200 <= resp.status < 300)

state_file.write_text(json.dumps({
    "failed_total": failed_total,
    "flux_total": flux_total,
    "last_run": now.isoformat(),
}, indent=2), encoding="utf-8")
PY
