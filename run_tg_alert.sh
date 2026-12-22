#!/bin/zsh
set -euo pipefail
cd /Users/dandiprayogi/ai-x402-server
set -a
[ -f .env ] && source .env
set +a
exec ./venv/bin/python telegram_alert.py
