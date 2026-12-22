import os, re, sys, urllib.request, urllib.error

SERVER_FILE = os.path.expanduser("~/ai-x402-server/server.py")
BASE_URL = os.environ.get("AI_SERVER_URL", "http://127.0.0.1:8000")

TARGET_PRICES = {
    "flux": (0.02, 0.15),
    "9_16": (0.02, 0.15),
    "default": (0.001, 0.02),
}

def classify(price, key):
    low, high = TARGET_PRICES.get(key, TARGET_PRICES["default"])
    if price < low:
        return f"KEMURAHAN (< ${low})"
    if price > high:
        return f"KEMAHALAN (> ${high})"
    return f"PAS (${low}-${high})"

def parse_server_py(path):
    findings = []
    if not os.path.exists(path):
        return findings
    num_re = re.compile(r"(price|cost|usdc|amount|fee)[^=\n]*=\s*['\"]?([0-9]+(?:\.[0-9]+)?)", re.I)
    with open(path, "r", encoding="utf-8", errors="ignore") as f:
        for idx, line in enumerate(f, 1):
            m = num_re.search(line)
            if m:
                val = float(m.group(2))
                findings.append((idx, m.group(1), val, line.strip()))
    return findings

def probe_endpoints():
    out = []
    for p in ("/", "/openapi.json", "/health"):
        url = BASE_URL.rstrip("/") + p
        try:
            req = urllib.request.Request(url, headers={"Accept": "application/json, text/html"})
            with urllib.request.urlopen(req, timeout=3) as resp:
                out.append((p, resp.status, dict(resp.headers)))
        except urllib.error.HTTPError as e:
            out.append((p, e.code, dict(e.headers)))
        except Exception as e:
            out.append((p, f"ERR: {e}", {}))
    return out

def main():
    print(f"=== Cek Harga Server: {BASE_URL} ===\n")
    findings = parse_server_py(SERVER_FILE)
    if findings:
        print("[Dari server.py]")
        for ln, _, val, raw in findings:
            low_s = raw.lower()
            key = "flux" if "flux" in low_s else ("9_16" if ("9:16" in low_s or "9_16" in low_s) else "default")
            print(f"  L{ln}: {val} -> {classify(val, key)} | {raw[:90]}")
    else:
        print("[Dari server.py] Tidak ada angka harga yang terdeteksi otomatis.")

    print("\n[Probe Endpoint Lokal]")
    for p, status, headers in probe_endpoints():
        pay = {k: v for k, v in headers.items() if any(t in k.lower() for t in ("pay", "x402", "price", "cost", "amount"))}
        print(f"  {p} -> status={status} | payment_headers={pay or '-'}")
    return 0

if __name__ == "__main__":
    sys.exit(main())
