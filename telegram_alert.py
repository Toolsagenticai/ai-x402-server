from __future__ import annotations

import json
import os
import urllib.request
from pathlib import Path

STATE_PATH = Path("logs/.telegram_alert_state.json")
FAILED_LEDGER = Path("logs/failed_charges.jsonl")
FLUX_ERRORS = Path("logs/flux_errors.jsonl")


def send_telegram(text: str) -> bool:
    token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.getenv("TELEGRAM_CHAT_ID", "").strip()
    if not token or not chat_id:
        return False
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    payload = json.dumps({
        "chat_id": chat_id,
        "text": text,
        "disable_web_page_preview": True,
    }).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        return 200 <= resp.status < 300


def _count_lines(path: Path) -> int:
    if not path.is_file():
        return 0
    return sum(1 for _ in path.open("r", encoding="utf-8", errors="ignore"))


def run_check() -> dict[str, int | bool]:
    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    state = json.loads(STATE_PATH.read_text(encoding="utf-8")) if STATE_PATH.is_file() else {}

    prev_failed = int(state.get("failed_lines", _count_lines(FAILED_LEDGER)))
    prev_flux = int(state.get("flux_lines", _count_lines(FLUX_ERRORS)))

    cur_failed = _count_lines(FAILED_LEDGER)
    cur_flux = _count_lines(FLUX_ERRORS)

    new_failed = max(0, cur_failed - prev_failed)
    new_flux = max(0, cur_flux - prev_flux)

    sent = False
    if new_failed > 0 or new_flux > 0:
        msg = (
            "[ai-x402-server alert]\n"
            f"failed_charges: +{new_failed} (total {cur_failed})\n"
            f"flux_errors: +{new_flux} (total {cur_flux})"
        )
        sent = send_telegram(msg)

    STATE_PATH.write_text(
        json.dumps({"failed_lines": cur_failed, "flux_lines": cur_flux}, indent=2),
        encoding="utf-8",
    )
    return {"new_failed": new_failed, "new_flux": new_flux, "sent": sent}


if __name__ == "__main__":
    print(json.dumps(run_check()))
