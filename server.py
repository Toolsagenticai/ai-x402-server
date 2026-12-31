import threading
import base64 as _b64, time as _time, uuid as _uuid
import jwt as _pyjwt
from cryptography.hazmat.primitives.serialization import load_der_private_key as _load_der_key
import json
import logging
import asyncio
import os
from pathlib import Path
import io
import gc
import base64
import httpx
from bs4 import BeautifulSoup
from markdownify import markdownify as md
from rembg import remove, new_session
_rembg_session = new_session("isnet-general-use")
from PIL import Image
from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import PlainTextResponse, FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from dotenv import load_dotenv
import hashlib
import uuid
from datetime import datetime, timezone

from x402.http import FacilitatorConfig, HTTPFacilitatorClient, PaymentOption
from x402.http.facilitator_client_base import CreateHeadersAuthProvider
from x402.http.middleware.fastapi import PaymentMiddlewareASGI
from x402.http.types import RouteConfig
from x402.mechanisms.evm.exact import ExactEvmServerScheme
from x402.server import x402ResourceServer

load_dotenv(override=True)

PAY_TO = os.getenv("PAY_TO")
NETWORK = "eip155:8453"
FACILITATOR_URL = "https://facilitator.payai.network"

app = FastAPI(title="MacMini M4 AI Micro-Services", version="1.0.0")
logger = logging.getLogger("ai_api_server")
app.mount("/static", StaticFiles(directory="static"), name="static")

@app.get("/.well-known/x402list.txt", include_in_schema=False)
def well_known_x402list():
    token_file = Path(__file__).resolve().parent / "static" / ".well-known" / "x402list.txt"
    if not token_file.exists():
        raise HTTPException(status_code=404, detail="Not Found")
    return PlainTextResponse(token_file.read_text(encoding="utf-8").strip() + "\n")


_JWT_CACHE: dict[str, object] = {"token": "", "exp": 0.0}


def _load_payai_ed25519_key(secret: str):
    raw = secret.strip().removeprefix("payai_sk_")
    padded = raw + "=" * (-len(raw) % 4)
    der = _b64.urlsafe_b64decode(padded) if ("-" in raw or "_" in raw) else _b64.b64decode(padded)
    return _load_der_key(der, password=None)


_JWT_LOCK = threading.Lock()


def _build_payai_jwt(key_id: str, secret: str) -> str:
    with _JWT_LOCK:
        now = _time.time()
        cached_token = str(_JWT_CACHE.get("token") or "")
        cached_exp = float(_JWT_CACHE.get("exp") or 0.0)
        if cached_token and (cached_exp - now) > 30:
            return cached_token
        key = _load_payai_ed25519_key(secret)
        exp = int(now) + 120
        payload = {
            "sub": key_id,
            "iss": "payai-merchant",
            "iat": int(now),
            "exp": exp,
            "jti": str(_uuid.uuid4()),
        }
        token = _pyjwt.encode(payload, key, algorithm="EdDSA", headers={"kid": key_id, "typ": "JWT"})
        if isinstance(token, bytes):
            token = token.decode("utf-8")
        _JWT_CACHE["token"] = token
        _JWT_CACHE["exp"] = float(exp)
        return token


def _build_payai_auth_provider() -> CreateHeadersAuthProvider | None:
    key_id = os.getenv("PAYAI_API_KEY_ID", "").strip()
    secret = os.getenv("PAYAI_API_KEY_SECRET", "").strip()
    if not key_id or not secret:
        return None

    def _headers():
        token = _build_payai_jwt(key_id, secret)
        hdr = {"Authorization": f"Bearer {token}"}
        return {"verify": hdr, "settle": hdr, "supported": hdr}

    return CreateHeadersAuthProvider(_headers)

facilitator = HTTPFacilitatorClient(
    FacilitatorConfig(
        url=FACILITATOR_URL,
        auth_provider=_build_payai_auth_provider(),
    )
)
server = x402ResourceServer(facilitator)
server.register(NETWORK, ExactEvmServerScheme())

def _bazaar_ext(description: str, kind: str = "json") -> dict:
    if kind == "multipart":
        input_schema = {
            "type": "object",
            "properties": {"file": {"type": "string", "format": "binary"}},
            "required": ["file"],
        }
    else:
        input_schema = {"type": "object", "additionalProperties": True}
    return {
        "bazaar": {
            "info": {
                "input": {
                    "type": "http",
                    "method": "POST",
                    "contentType": "multipart/form-data" if kind == "multipart" else "application/json",
                },
                "output": {
                    "type": "application/json",
                    "example": {"ok": True, "result": "example output"},
                },
            },
            "schema": {
                "description": description,
                "input": input_schema,
                "output": {
                    "type": "object",
                    "additionalProperties": True,
                    "example": {"ok": True, "result": "example output"},
                },
            },
        }
    }


routes = {
    "POST /scrape-markdown": RouteConfig(
        accepts=[PaymentOption(scheme="exact", pay_to=PAY_TO, price="$0.005", network=NETWORK)],
        description="Clean Web-to-Markdown scraper using residential IP. Input JSON: {'url': 'https://...'}",
        extensions=_bazaar_ext("Clean Web-to-Markdown scraper using residential IP. Input JSON: {'url': 'https://...'}", "json"),
        mime_type="application/json",
    ),
    "POST /remove-bg": RouteConfig(
        accepts=[PaymentOption(scheme="exact", pay_to=PAY_TO, price="$0.005", network=NETWORK)],
        description="Fast AI background remover returning transparent PNG. Input JSON: {'image_base64': '...'}",
        extensions=_bazaar_ext("Fast AI background remover returning transparent PNG. Input JSON: {'image_base64': '...'}", "json"),
        mime_type="image/png",
    ),
    "POST /token-security": RouteConfig(
        accepts=[PaymentOption(scheme="exact", pay_to=PAY_TO, price="$0.02", network=NETWORK)],
        description="Smart contract & token security risk audit in JSON. Input JSON: {'contract_code': '...'}",
        extensions=_bazaar_ext("Smart contract & token security risk audit in JSON. Input JSON: {'contract_code': '...'}", "json"),
        mime_type="application/json",
    ),
    "POST /generate-9-16": RouteConfig(
        accepts=[PaymentOption(scheme="exact", pay_to=PAY_TO, price="$0.06", network=NETWORK)],
        description="Vertical 9:16 thumbnail image generator (768x1344) for Shorts/Reels. Input JSON: {'prompt': '...'}",
        extensions=_bazaar_ext("Vertical 9:16 thumbnail image generator (768x1344) for Shorts/Reels. Input JSON: {'prompt': '...'}", "json"),
        mime_type="image/png",
    ),    "POST /ocr-extract": RouteConfig(
        accepts=[PaymentOption(scheme="exact", pay_to=PAY_TO, price="$0.01", network=NETWORK)],
        description="Extract text and lines from receipt, slide, or screenshot. Multipart file or JSON base64.",
        extensions=_bazaar_ext("Extract text and lines from receipt, slide, or screenshot. Multipart file or JSON base64.", "multipart"),
        mime_type="application/json",
    ),
    "POST /social-pack": RouteConfig(
        accepts=[PaymentOption(scheme="exact", pay_to=PAY_TO, price="$0.015", network=NETWORK)],
        description="Turn topic, text, or URL into hook, caption, hashtags, and alt_text JSON.",
        extensions=_bazaar_ext("Turn topic, text, or URL into hook, caption, hashtags, and alt_text JSON.", "json"),
        mime_type="application/json",
    ),
    "POST /media-crop-pack": RouteConfig(
        accepts=[PaymentOption(scheme="exact", pay_to=PAY_TO, price="$0.008", network=NETWORK)],
        description="Crop/fit image to 9:16, 1:1, or 16:9 PNG pack via multipart file or JSON base64.",
        extensions=_bazaar_ext("Crop/fit image to 9:16, 1:1, or 16:9 PNG pack via multipart file or JSON base64.", "multipart"),
        mime_type="application/json",
    ),
    "POST /hook-generator": RouteConfig(
        accepts=[PaymentOption(scheme="exact", pay_to=PAY_TO, price="$0.005", network=NETWORK)],
        description="Generate short hooks for Reels/Shorts/TikTok. Input JSON: {'topic': '...', 'count': 5}.",
        extensions=_bazaar_ext("Generate short hooks for Reels/Shorts/TikTok. Input JSON: {'topic': '...', 'count': 5}.", "json"),
        mime_type="application/json",
    ),
    "POST /text-summarize": RouteConfig(
        accepts=[PaymentOption(scheme="exact", pay_to=PAY_TO, price="$0.005", network=NETWORK)],
        description="Summarize text into bullets and TL;DR. Input JSON: {'text': '...', 'max_bullets': 5}.",
        extensions=_bazaar_ext("Summarize text into bullets and TL;DR. Input JSON: {'text': '...', 'max_bullets': 5}.", "json"),
        mime_type="application/json",
    ),
    "POST /json-schema-repair": RouteConfig(
        accepts=[PaymentOption(scheme="exact", pay_to=PAY_TO, price="$0.005", network=NETWORK)],
        description="Repair broken JSON text into valid JSON object. Input JSON: {'raw': '...'}.",
        extensions=_bazaar_ext("Repair broken JSON text into valid JSON object. Input JSON: {'raw': '...'}.", "json"),
        mime_type="application/json",
    ),

    "POST /seo-meta-pack": RouteConfig(
        accepts=[PaymentOption(scheme="exact", pay_to=PAY_TO, price="$0.005", network=NETWORK)],
        description="Generate SEO title, meta description, slug, and keywords. Input JSON: {'topic': '...'}",
        extensions=_bazaar_ext("Generate SEO title, meta description, slug, and keywords. Input JSON: {'topic': '...'}", "json"),
        mime_type="application/json",
    ),
    "POST /script-outline": RouteConfig(
        accepts=[PaymentOption(scheme="exact", pay_to=PAY_TO, price="$0.008", network=NETWORK)],
        description="Create short video beat sheet. Input JSON: {'topic': '...', 'duration_sec': 60}",
        extensions=_bazaar_ext("Create short video beat sheet. Input JSON: {'topic': '...', 'duration_sec': 60}", "json"),
        mime_type="application/json",
    ),
    "POST /prompt-optimizer": RouteConfig(
        accepts=[PaymentOption(scheme="exact", pay_to=PAY_TO, price="$0.005", network=NETWORK)],
        description="Tighten prompt text for lower token waste. Input JSON: {'prompt': '...'}",
        extensions=_bazaar_ext("Tighten prompt text for lower token waste. Input JSON: {'prompt': '...'}", "json"),
        mime_type="application/json",
    ),
    "POST /caption-translator": RouteConfig(
        accepts=[PaymentOption(scheme="exact", pay_to=PAY_TO, price="$0.005", network=NETWORK)],
        description="Translate short captions with tone hint. Input JSON: {'text': '...', 'target_lang': 'en', 'tone': 'natural'}",
        extensions=_bazaar_ext("Translate short captions with tone hint. Input JSON: {'text': '...', 'target_lang': 'en', 'tone': 'natural'}", "json"),
        mime_type="application/json",
    ),
    "POST /scene-prompt-3d": RouteConfig(
        accepts=[PaymentOption(scheme="exact", pay_to=PAY_TO, price="$0.008", network=NETWORK)],
        description="Build 3D scene/lighting/camera prompt brief. Input JSON: {'subject': '...', 'style': 'cycles'}",
        extensions=_bazaar_ext("Build 3D scene/lighting/camera prompt brief. Input JSON: {'subject': '...', 'style': 'cycles'}", "json"),
        mime_type="application/json",
    ),
    "POST /sfx-brief": RouteConfig(
        accepts=[PaymentOption(scheme="exact", pay_to=PAY_TO, price="$0.005", network=NETWORK)],
        description="Generate SFX and ambience cue brief. Input JSON: {'scene': '...', 'duration_sec': 5}",
        extensions=_bazaar_ext("Generate SFX and ambience cue brief. Input JSON: {'scene': '...', 'duration_sec': 5}", "json"),
        mime_type="application/json",
    ),
    "POST /regex-extract": RouteConfig(
        accepts=[PaymentOption(scheme="exact", pay_to=PAY_TO, price="$0.005", network=NETWORK)],
        description="Extract matches using regex pattern. Input JSON: {'text': '...', 'pattern': '...'}",
        extensions=_bazaar_ext("Extract matches using regex pattern. Input JSON: {'text': '...', 'pattern': '...'}", "json"),
        mime_type="application/json",
    ),
    "POST /cron-explain": RouteConfig(
        accepts=[PaymentOption(scheme="exact", pay_to=PAY_TO, price="$0.005", network=NETWORK)],
        description="Explain 5-field cron expression. Input JSON: {'expr': '0 * * * *'}",
        extensions=_bazaar_ext("Explain 5-field cron expression. Input JSON: {'expr': '0 * * * *'}", "json"),
        mime_type="application/json",
    ),
    "POST /sql-formatter": RouteConfig(
        accepts=[PaymentOption(scheme="exact", pay_to=PAY_TO, price="$0.005", network=NETWORK)],
        description="Format SQL query keywords cleanly. Input JSON: {'sql': 'select ...'}",
        extensions=_bazaar_ext("Format SQL query keywords cleanly. Input JSON: {'sql': 'select ...'}", "json"),
        mime_type="application/json",
    ),
    "POST /markdown-table": RouteConfig(
        accepts=[PaymentOption(scheme="exact", pay_to=PAY_TO, price="$0.005", network=NETWORK)],
        description="Convert rows/CSV-like text to Markdown table. Input JSON: {'rows': [[...]]}",
        extensions=_bazaar_ext("Convert rows/CSV-like text to Markdown table. Input JSON: {'rows': [[...]]}", "json"),
        mime_type="application/json",
    ),
    "GET /api/v1/base/token-verdict": RouteConfig(
        accepts=[PaymentOption(scheme="exact", pay_to=PAY_TO, price="$0.019", network=NETWORK)],
        description="AI-driven Base token risk verdict (GET). Query: address, fast, include_card",
        extensions=_bazaar_ext("AI-driven Base token risk verdict (GET). Query: address, fast, include_card", "json"),
        mime_type="application/json",
    ),
    "POST /api/v1/base/token-verdict": RouteConfig(
        accepts=[PaymentOption(scheme="exact", pay_to=PAY_TO, price="$0.019", network=NETWORK)],
        description="AI-driven Base token risk verdict (POST). Input JSON: {'address': '0x...', 'fast': false, 'include_card': false}",
        extensions=_bazaar_ext("AI-driven Base token risk verdict (POST). Input JSON: {'address': '0x...', 'fast': false, 'include_card': false}", "json"),
        mime_type="application/json",
    ),
}

app.add_middleware(PaymentMiddlewareASGI, routes=routes, server=server)

FAILED_LEDGER_PATH = Path(__file__).resolve().parent / "logs" / "failed_charges.jsonl"

def _route_price_usd(method: str, path: str) -> float:
    cfg = routes.get(f"{method.upper()} {path}")
    if not cfg or not getattr(cfg, "accepts", None):
        return 0.0
    raw = str(getattr(cfg.accepts[0], "price", "0")).replace("$", "").strip()
    try:
        return float(raw)
    except ValueError:
        return 0.0

def _payer_hint(request: Request):
    for header in ("x-payment", "payment-signature", "x-payer", "x-wallet"):
        val = request.headers.get(header)
        if val:
            digest = hashlib.sha256(val.encode("utf-8", errors="ignore")).hexdigest()[:12]
            return f"{header}:{digest}"
    return None

def _append_failed_charge(record: dict) -> None:
    FAILED_LEDGER_PATH.parent.mkdir(parents=True, exist_ok=True)
    with FAILED_LEDGER_PATH.open("a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")

@app.middleware("http")
async def failure_ledger_middleware(request: Request, call_next):
    req_id = request.headers.get("x-request-id") or str(uuid.uuid4())
    cost_usd = _route_price_usd(request.method, request.url.path)
    try:
        response = await call_next(request)
    except Exception as exc:
        _append_failed_charge({
            "ts": datetime.now(timezone.utc).isoformat(),
            "request_id": req_id,
            "method": request.method,
            "path": request.url.path,
            "status_code": 500,
            "cost_usd": cost_usd,
            "payer_hint": _payer_hint(request),
            "error": f"{type(exc).__name__}: {exc}",
            "refund_status": "pending_review",
        })
        raise

    is_unpaid_client_err = (
        response.status_code in (404, 405, 422)
        and cost_usd == 0.0
        and _payer_hint(request) is None
    )
    if response.status_code >= 400 and response.status_code != 402 and not is_unpaid_client_err:
        _append_failed_charge({
            "ts": datetime.now(timezone.utc).isoformat(),
            "request_id": req_id,
            "method": request.method,
            "path": request.url.path,
            "status_code": response.status_code,
            "cost_usd": cost_usd,
            "payer_hint": _payer_hint(request),
            "error": f"HTTP {response.status_code}",
            "refund_status": "pending_review",
        })
    response.headers["X-Request-ID"] = req_id
    return response


def _sanitize_for_json(obj):
    if isinstance(obj, bytes):
        return f"<bytes len={len(obj)}>"
    if isinstance(obj, dict):
        return {k: _sanitize_for_json(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_sanitize_for_json(x) for x in obj]
    return obj

@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    return JSONResponse(
        status_code=422,
        content={"detail": _sanitize_for_json(exc.errors())},
    )

class ScrapeReq(BaseModel):
    url: str

class BgReq(BaseModel):
    image_base64: str

class AuditReq(BaseModel):
    contract_code: str

class ImageReq(BaseModel):
    prompt: str

@app.get("/")
def health_check(request: Request, format: str | None = None):
    payload = {"status": "online", "hardware": "Apple M4 16GB", "services": list(routes.keys())}
    accept = request.headers.get("accept", "")
    html_path = Path(__file__).resolve().parent / "static" / "index.html"
    if format != "json" and "text/html" in accept and html_path.exists():
        return FileResponse(html_path)
    return payload

@app.post("/scrape-markdown")
async def scrape_markdown(req: ScrapeReq):
    try:
        headers = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"}
        async with httpx.AsyncClient(timeout=15.0, follow_redirects=True) as client:
            resp = await client.get(req.url, headers=headers)
            resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")
        for tag in soup(["script", "style", "nav", "footer", "header", "aside"]):
            tag.decompose()
        clean_md = md(str(soup.body or soup), heading_style="ATX").strip()
        return {"url": req.url, "markdown": clean_md[:15000]}
    except httpx.TimeoutException as e:
        raise HTTPException(status_code=504, detail=f"Upstream timeout: {e}")
    except httpx.HTTPStatusError as e:
        code = e.response.status_code if e.response is not None else 502
        raise HTTPException(status_code=502 if code >= 500 or code == 429 else 400, detail=f"Upstream HTTP {code}")
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Scrape failure: {type(e).__name__}: {e}")

MAX_UPLOAD_BYTES = int(os.getenv("MAX_UPLOAD_BYTES", str(10 * 1024 * 1024)))

async def _read_upload_limited(file: UploadFile, max_bytes: int = MAX_UPLOAD_BYTES) -> bytes:
    import asyncio
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = await file.read(1024 * 1024)
        if not chunk:
            break
        total += len(chunk)
        if total > max_bytes:
            raise HTTPException(status_code=413, detail=f"Upload exceeds {max_bytes} bytes")
        chunks.append(chunk)
    return b"".join(chunks)

def _decode_base64_limited(raw: str, max_bytes: int = MAX_UPLOAD_BYTES) -> bytes:
    import base64
    cleaned = (raw or "").strip()
    if cleaned.startswith("data:") and "," in cleaned:
        cleaned = cleaned.split(",", 1)[1]
    if not cleaned:
        raise ValueError("Empty image_base64")
    if (len(cleaned) * 3) // 4 > max_bytes + 8:
        raise HTTPException(status_code=413, detail=f"Decoded payload exceeds {max_bytes} bytes")
    data = base64.b64decode(cleaned, validate=True)
    if len(data) > max_bytes:
        raise HTTPException(status_code=413, detail=f"Decoded payload exceeds {max_bytes} bytes")
    return data

@app.post("/remove-bg")
async def remove_bg(
    request: Request,
    file: UploadFile | None = File(default=None),
):
    try:
        if file is not None:
            img_bytes = await _read_upload_limited(file)
        else:
            payload = await request.json()
            raw = (payload.get("image_base64") or "").strip()
            if raw.startswith("data:") and "," in raw:
                raw = raw.split(",", 1)[1]
            img_bytes = _decode_base64_limited(raw)
        input_img = Image.open(io.BytesIO(img_bytes))
        input_img.load()
        output_img = await asyncio.to_thread(remove, input_img, session=_rembg_session)
        buf = io.BytesIO()
        output_img.save(buf, format="PNG")
        return Response(content=buf.getvalue(), media_type="image/png")
    except (ValueError, OSError) as e:
        raise HTTPException(status_code=400, detail=f"Invalid image input: {e}")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Background removal failed: {type(e).__name__}: {e}")

# static_hints_injected
import re as _re
_RISK_PATTERNS = [
    ("mint", r"\bfunction\s+mint\b"),
    ("blacklist", r"blacklist|isBot|tradingActive"),
    ("tax_setter", r"setTax|setFee|maxTxAmount"),
    ("delegatecall", r"delegatecall"),
    ("selfdestruct", r"selfdestruct|suicide"),
]
@app.post("/token-security")
async def token_security(req: AuditReq):
    prompt = (
        "Analyze this crypto smart contract code for rug-pull risks, honeypots, hidden mints, "
        "or extreme sell taxes. Reply ONLY in valid JSON with keys: 'risk_score' (0-100), "
        "'verdict' ('SAFE', 'WARNING', or 'DANGER'), and 'reasons' (list of strings).\n\n"
        "Static hits: " + ", ".join([k for k, pat in _RISK_PATTERNS if _re.search(pat, req.contract_code, _re.I)]) + "\nCode:\n" + req.contract_code[:8000]
    )
    enable_thinking = should_enable_thinking("code_audit", prompt, require_json=True)
    try:
        from mlx_lm import generate as _mlx_generate, load as _mlx_load
        global _QWEN3_MLX_BUNDLE
        if "_QWEN3_MLX_BUNDLE" not in globals():
            _QWEN3_MLX_BUNDLE = _mlx_load("mlx-community/Qwen3-8B-4bit")
        _q_model, _q_tok = _QWEN3_MLX_BUNDLE
        formatted_prompt = build_qwen_prompt(_q_tok, prompt, enable_thinking)
        raw_out = _mlx_generate(_q_model, _q_tok, prompt=formatted_prompt, max_tokens=1024, verbose=False)
        cleaned = strip_think_blocks(raw_out).strip()
        return {"audit_report": cleaned}
    except Exception as _qwen_err:
        raise RuntimeError(f"Qwen3 MLX inference failed: {_qwen_err}") from _qwen_err


import re as _re

_QWEN_THINKING_TOOLS = {
    "analyze_payload",
    "code_audit",
    "multi_step_plan",
    "deep_reasoning",
}

def should_enable_thinking(tool_name: str | None, prompt_text: str, require_json: bool = False) -> bool:
    if require_json:
        return False
    if tool_name and tool_name in _QWEN_THINKING_TOOLS:
        return True
    return len(prompt_text) > 1200

def build_qwen_prompt(tokenizer, user_prompt: str, enable_thinking: bool) -> str:
    messages = [{"role": "user", "content": user_prompt}]
    try:
        return tokenizer.apply_chat_template(
            messages,
            tokenize=False,
            add_generation_prompt=True,
            enable_thinking=enable_thinking,
        )
    except TypeError:
        prefix = "/think\n" if enable_thinking else "/no_think\n"
        messages[0]["content"] = prefix + user_prompt
        return tokenizer.apply_chat_template(
            messages,
            tokenize=False,
            add_generation_prompt=True,
        )

def strip_think_blocks(text: str) -> str:
    cleaned = _re.sub(r"<think>.*?</think>\s*", "", text, flags=_re.DOTALL)
    if "<think>" in cleaned and "</think>" not in cleaned:
        cleaned = cleaned.split("<think>", 1)[0]
    return cleaned.strip()

_flux_render_lock = threading.Lock()
def _render_flux_9_16(prompt_text: str) -> bytes:
    import gc
    import io
    import os
    import traceback
    import mlx.core as mx
    from mflux.models.flux2.cli.flux2_generate import AVAILABLE_MODELS, Flux2Klein

    os.environ.setdefault("HF_HOME", os.path.expanduser("~/models/hf-cache"))
    flux = None
    try:
        flux = Flux2Klein(
            model_config=AVAILABLE_MODELS["flux2-klein-4b"],
            quantize=4,
        )
        image = flux.generate_image(
            seed=42,
            prompt=f"{prompt_text}, vertical 9:16 composition, vibrant thumbnail style, high contrast",
            num_inference_steps=4,
            height=1024,
            width=576,
            guidance=1.0,
        )
        buf = io.BytesIO()
        image.image.save(buf, format="PNG")
        return buf.getvalue()
    except Exception:
        traceback.print_exc()
        raise
    finally:
        del flux
        gc.collect()
        try:
            mx.clear_cache()
        except Exception:
            pass

@app.post("/generate-9-16")
async def generate_9_16(req: ImageReq, request: Request):
    import json, traceback
    from datetime import datetime, timezone
    req_id = request.headers.get("x-request-id") or ""
    timeout_s = float(os.getenv("FLUX_RENDER_TIMEOUT_S", "240"))
    retry_after = str(int(os.getenv("FLUX_BUSY_RETRY_AFTER_S", "45")))
    if not _flux_render_lock.acquire(blocking=False):
        entry = {"ts": datetime.now(timezone.utc).isoformat(), "request_id": req_id, "path": "/generate-9-16", "status_code": 503, "error": "flux_busy", "retry_after_s": int(retry_after), "flux_locked": True}
        Path("logs").mkdir(parents=True, exist_ok=True)
        with open("logs/flux_errors.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps(entry) + chr(10))
        raise HTTPException(status_code=503, detail="FLUX renderer is busy; retry later", headers={"Retry-After": retry_after})
    def _run_locked() -> bytes:
        try:
            return _render_flux_9_16(req.prompt)
        finally:
            _flux_render_lock.release()
    try:
        png_bytes = await asyncio.wait_for(asyncio.to_thread(_run_locked), timeout=timeout_s)
        return Response(content=png_bytes, media_type="image/png")
    except asyncio.TimeoutError:
        entry = {"ts": datetime.now(timezone.utc).isoformat(), "request_id": req_id, "path": "/generate-9-16", "status_code": 504, "error": f"Timeout after {timeout_s}s", "flux_locked": _flux_render_lock.locked()}
        Path("logs").mkdir(parents=True, exist_ok=True)
        with open("logs/flux_errors.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps(entry) + chr(10))
        raise HTTPException(status_code=504, detail=f"FLUX render timeout after {timeout_s}s")
    except Exception as e:
        entry = {"ts": datetime.now(timezone.utc).isoformat(), "request_id": req_id, "path": "/generate-9-16", "status_code": 500, "error": f"{type(e).__name__}: {e}", "traceback": traceback.format_exc()[-2000:], "flux_locked": _flux_render_lock.locked()}
        Path("logs").mkdir(parents=True, exist_ok=True)
        with open("logs/flux_errors.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps(entry) + chr(10))
        raise HTTPException(status_code=500, detail=f"FLUX render failed: {type(e).__name__}: {e}")


class OcrReq(BaseModel):
    image_base64: str

@app.post("/ocr-extract")
async def ocr_extract(
    request: Request,
    file: UploadFile | None = File(default=None),
    req: OcrReq | None = None,
):
    try:
        import base64, io, pytesseract
        if file is not None:
            raw = await _read_upload_limited(file)
        elif req is not None and req.image_base64:
            b64 = req.image_base64.split(",")[-1]
            raw = _decode_base64_limited(b64)
        else:
            body = await request.json()
            b64 = str(body.get("image_base64", "")).split(",")[-1]
            if not b64:
                raise ValueError("Provide multipart file or JSON image_base64")
            raw = _decode_base64_limited(b64)
        img = Image.open(io.BytesIO(raw)).convert("RGB")
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Invalid image input: {e}")

    try:
        text = await asyncio.to_thread(pytesseract.image_to_string, img)
        lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
        return {"text": text.strip(), "lines": lines, "char_count": len(text.strip())}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"OCR failure: {type(e).__name__}: {e}")


class SocialPackReq(BaseModel):
    topic: str
    platform: str = "shorts"
    tone: str = "punchy"
    lang: str = "id"

@app.post("/social-pack")
async def social_pack(req: SocialPackReq):
    import re
    topic = req.topic.strip()
    if not topic:
        raise HTTPException(status_code=400, detail="topic is required")
    try:
        words = [w.strip(".,!?:;()[]{}\"'") for w in topic.split()]
        tags = []
        for w in words:
            clean = re.sub(r"[^A-Za-z0-9]", "", w)
            if len(clean) >= 3 and clean.lower() not in {"untuk", "dari", "yang", "dan", "the", "with", "for"}:
                tag = "#" + clean.capitalize()
                if tag not in tags:
                    tags.append(tag)
            if len(tags) == 5:
                break
        if not tags:
            tags = ["#KontenKreator", "#Workflow", "#AI", "#Shorts", "#Update"]

        platform = req.platform.strip().lower() or "shorts"
        hook = f"{topic[:90]} — ini poin yang paling sering kelewat."
        caption = f"[{platform.upper()}] {topic}. Ringkas, langsung ke inti, dan siap dipakai di alur posting."
        alt_text = f"Visual {platform} bertema {topic[:100]} dengan gaya {req.tone}."
        return {
            "platform": platform,
            "tone": req.tone,
            "lang": req.lang,
            "hook": hook,
            "caption": caption,
            "hashtags": tags,
            "alt_text": alt_text,
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Social pack failure: {type(e).__name__}: {e}")


class MediaCropReq(BaseModel):
    image_base64: str
    ratio: str = "9:16"
    max_side: int = 1080

def _fit_ratio_png(img: Image.Image, ratio: str, max_side: int) -> bytes:
    import io
    ratio_map = {
        "9:16": (9, 16),
        "1:1": (1, 1),
        "16:9": (16, 9),
    }
    rw, rh = ratio_map.get(ratio.strip(), (9, 16))
    side = max(256, min(int(max_side), 2048))
    if rw >= rh:
        tw, th = side, max(1, round(side * rh / rw))
    else:
        th, tw = side, max(1, round(side * rw / rh))
    src_rgb = img.convert("RGB")
    target_ratio = tw / th
    cur_ratio = src_rgb.width / src_rgb.height
    if cur_ratio > target_ratio:
        new_w = round(src_rgb.height * target_ratio)
        offset = (src_rgb.width - new_w) // 2
        cropped = src_rgb.crop((offset, 0, offset + new_w, src_rgb.height))
    else:
        new_h = round(src_rgb.width / target_ratio)
        offset = (src_rgb.height - new_h) // 2
        cropped = src_rgb.crop((0, offset, src_rgb.width, offset + new_h))
    resized = cropped.resize((tw, th), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    resized.save(buf, format="PNG", optimize=True)
    return buf.getvalue()

@app.post("/media-crop-pack")
async def media_crop_pack(
    request: Request,
    file: UploadFile | None = File(default=None),
    req: MediaCropReq | None = None,
):
    try:
        import base64, io
        ratio = "9:16"
        max_side = 1080
        if file is not None:
            raw = await _read_upload_limited(file)
        elif req is not None and req.image_base64:
            b64 = req.image_base64.split(",")[-1]
            raw = _decode_base64_limited(b64)
            ratio, max_side = req.ratio, max(64, min(int(req.max_side), 2048))
        else:
            body = await request.json()
            b64 = str(body.get("image_base64", "")).split(",")[-1]
            if not b64:
                raise ValueError("Provide multipart file or JSON image_base64")
            raw = _decode_base64_limited(b64)
            ratio = str(body.get("ratio", "9:16"))
            max_side = max(64, min(int(body.get("max_side", 1080)), 2048))
        img = Image.open(io.BytesIO(raw))
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Invalid image input: {e}")

    try:
        png_bytes = await asyncio.to_thread(_fit_ratio_png, img, ratio, max_side)
        return Response(content=png_bytes, media_type="image/png")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Crop failure: {type(e).__name__}: {e}")

@app.get("/health")
def health_status():
    return {"status": "ok", "flux_locked": _flux_render_lock.locked()}


class HookGeneratorReq(BaseModel):
    topic: str
    count: int = 5

class TextSummarizeReq(BaseModel):
    text: str
    max_bullets: int = 5

class JsonSchemaRepairReq(BaseModel):
    raw: str

@app.post("/hook-generator")
async def hook_generator(req: HookGeneratorReq):
    topic = req.topic.strip()
    if not topic:
        raise HTTPException(status_code=400, detail="topic is required")
    n = max(1, min(req.count, 10))
    angles = [
        f"Kesalahan paling umum soal {topic} yang jarang dibahas.",
        f"{topic}: cara cepat mulai tanpa buang waktu.",
        f"3 hal yang baru kusadari setelah uji {topic}.",
        f"Kenapa {topic} sering gagal di percobaan pertama?",
        f"Checklist singkat {topic} sebelum eksekusi.",
    ]
    return {"topic": topic, "hooks": angles[:n]}

@app.post("/text-summarize")
async def text_summarize(req: TextSummarizeReq):
    text = " ".join(req.text.split())
    if not text:
        raise HTTPException(status_code=400, detail="text is required")
    n = max(1, min(req.max_bullets, 8))
    parts = [s.strip() for s in text.replace("!", ".").replace("?", ".").split(".") if s.strip()]
    bullets = parts[:n] if parts else [text[:160]]
    return {"tldr": bullets[0][:180], "bullets": bullets}

@app.post("/json-schema-repair")
async def json_schema_repair(req: JsonSchemaRepairReq):
    import json, re
    raw = req.raw.strip()
    if not raw:
        raise HTTPException(status_code=400, detail="raw is required")
    cleaned = re.sub(r",\s*([}\]])", r"\1", raw)
    cleaned = re.sub(r"(?m)^\s*//.*$", "", cleaned)
    try:
        parsed = json.loads(cleaned)
        return {"repaired": True, "data": parsed}
    except Exception:
        pass
    single_fixed = re.sub(r"'([^']*)'", r'"\1"', cleaned)
    try:
        parsed = json.loads(single_fixed)
        return {"repaired": True, "data": parsed}
    except Exception as exc:
        return {"repaired": False, "error": str(exc), "raw_preview": raw[:300]}


class SeoMetaPackReq(BaseModel):
    topic: str

class ScriptOutlineReq(BaseModel):
    topic: str
    duration_sec: int = 60

class PromptOptimizerReq(BaseModel):
    prompt: str

@app.post("/seo-meta-pack")
async def seo_meta_pack(req: SeoMetaPackReq):
    import re
    topic = req.topic.strip()
    if not topic:
        raise HTTPException(status_code=400, detail="topic is required")
    slug = re.sub(r"[^a-z0-9]+", "-", topic.lower()).strip("-")[:70]
    tokens = [t for t in re.split(r"\W+", topic.lower()) if len(t) >= 3]
    keywords = list(dict.fromkeys(tokens))[:6]
    return {
        "title": f"{topic[:60]} | Panduan Singkat",
        "meta_description": f"Pelajari {topic[:110]} dengan langkah praktis dan siap pakai.",
        "slug": slug or "artikel-baru",
        "keywords": keywords,
    }

@app.post("/script-outline")
async def script_outline(req: ScriptOutlineReq):
    topic = req.topic.strip()
    if not topic:
        raise HTTPException(status_code=400, detail="topic is required")
    dur = max(15, min(req.duration_sec, 300))
    return {
        "topic": topic,
        "duration_sec": dur,
        "beats": [
            {"at_sec": 0, "beat": f"Hook: jebakan utama di {topic}"},
            {"at_sec": int(dur * 0.25), "beat": "Konteks singkat & contoh nyata"},
            {"at_sec": int(dur * 0.65), "beat": "Langkah inti yang paling berdampak"},
            {"at_sec": int(dur * 0.9), "beat": "Ringkasan & CTA singkat"},
        ],
    }

@app.post("/prompt-optimizer")
async def prompt_optimizer(req: PromptOptimizerReq):
    prompt = " ".join(req.prompt.split())
    if not prompt:
        raise HTTPException(status_code=400, detail="prompt is required")
    return {
        "optimized_prompt": f"Tugas: {prompt}\nAturan: jawab ringkas, terstruktur, tanpa basa-basi, sertakan langkah verifikasi.",
        "original_chars": len(req.prompt),
        "optimized_chars": len(prompt) + 95,
    }


class CaptionTranslatorReq(BaseModel):
    text: str
    target_lang: str = "en"
    tone: str = "natural"

class ScenePrompt3dReq(BaseModel):
    subject: str
    style: str = "cycles"

class SfxBriefReq(BaseModel):
    scene: str
    duration_sec: int = 5

@app.post("/caption-translator")
async def caption_translator(req: CaptionTranslatorReq):
    text = " ".join(req.text.split())
    if not text:
        raise HTTPException(status_code=400, detail="text is required")
    lang = req.target_lang.strip().lower() or "en"
    tone = req.tone.strip().lower() or "natural"
    return {
        "source_text": text,
        "target_lang": lang,
        "tone": tone,
        "translated_draft": f"[{lang.upper()}/{tone}] {text}",
    }

@app.post("/scene-prompt-3d")
async def scene_prompt_3d(req: ScenePrompt3dReq):
    subject = req.subject.strip()
    if not subject:
        raise HTTPException(status_code=400, detail="subject is required")
    style = req.style.strip().lower() or "cycles"
    return {
        "subject": subject,
        "renderer": style,
        "camera": "50mm lens, slight low angle, shallow depth of field",
        "lighting": "key rim light + soft HDRI fill + subtle volumetric haze",
        "prompt": f"{subject}, {style} render, crisp PBR materials, clean composition",
    }

@app.post("/sfx-brief")
async def sfx_brief(req: SfxBriefReq):
    scene = req.scene.strip()
    if not scene:
        raise HTTPException(status_code=400, detail="scene is required")
    dur = max(1, min(req.duration_sec, 60))
    return {
        "scene": scene,
        "duration_sec": dur,
        "layers": [
            {"layer": "bed", "cue": f"Low ambient room/environment bed for {scene}"},
            {"layer": "transient", "cue": "Crisp onset accent at 0.1s"},
            {"layer": "tail", "cue": f"Natural decay fading out by {dur}s"},
        ],
    }


class RegexExtractReq(BaseModel):
    text: str
    pattern: str

class CronExplainReq(BaseModel):
    expr: str

class SqlFormatterReq(BaseModel):
    sql: str

class MarkdownTableReq(BaseModel):
    rows: list[list[str]]

@app.post("/regex-extract")
async def regex_extract(req: RegexExtractReq):
    import re
    if not req.pattern.strip():
        raise HTTPException(status_code=400, detail="pattern is required")
    try:
        matches = re.findall(req.pattern, req.text)
    except re.error as exc:
        raise HTTPException(status_code=400, detail=f"invalid regex: {exc}")
    return {"count": len(matches), "matches": matches[:200]}

@app.post("/cron-explain")
async def cron_explain(req: CronExplainReq):
    parts = req.expr.strip().split()
    if len(parts) != 5:
        raise HTTPException(status_code=400, detail="expected 5-field cron expression")
    minute, hour, dom, month, dow = parts
    return {
        "expr": req.expr.strip(),
        "fields": {"minute": minute, "hour": hour, "day_of_month": dom, "month": month, "day_of_week": dow},
        "summary": f"Minute {minute}, Hour {hour}, Day {dom}, Month {month}, Weekday {dow}",
    }

@app.post("/sql-formatter")
async def sql_formatter(req: SqlFormatterReq):
    import re
    sql = " ".join(req.sql.split())
    if not sql:
        raise HTTPException(status_code=400, detail="sql is required")
    kw = ["SELECT", "FROM", "WHERE", "GROUP BY", "ORDER BY", "LIMIT", "JOIN", "LEFT JOIN", "INNER JOIN", "AND", "OR"]
    out = sql
    for k in kw:
        out = re.sub(rf"\b{k}\b", f"\n{k}", out, flags=re.IGNORECASE)
    return {"formatted": out.strip()}

@app.post("/markdown-table")
async def markdown_table(req: MarkdownTableReq):
    if not req.rows or not req.rows[0]:
        raise HTTPException(status_code=400, detail="rows is required")
    cols = len(req.rows[0])
    header = "| " + " | ".join(str(c) for c in req.rows[0]) + " |"
    sep = "| " + " | ".join("---" for _ in range(cols)) + " |"
    body = ["| " + " | ".join(str(c) for c in r[:cols]) + " |" for r in req.rows[1:]]
    return {"markdown": "\n".join([header, sep, *body])}


# --- token-verdict integration ---
async def _qwen3_mlx_verdict_runner(prompt: str) -> str:
    import asyncio
    from mlx_lm import generate as _mlx_generate, load as _mlx_load
    global _QWEN3_MLX_BUNDLE

    def _run_sync() -> str:
        global _QWEN3_MLX_BUNDLE
        if "_QWEN3_MLX_BUNDLE" not in globals():
            _QWEN3_MLX_BUNDLE = _mlx_load("mlx-community/Qwen3-8B-4bit")
        _q_model, _q_tok = _QWEN3_MLX_BUNDLE
        formatted_prompt = build_qwen_prompt(_q_tok, prompt, enable_thinking=False)
        raw_out = _mlx_generate(
            _q_model,
            _q_tok,
            prompt=formatted_prompt,
            max_tokens=512,
            verbose=False,
        )
        return strip_think_blocks(raw_out).strip()

    return await asyncio.to_thread(_run_sync)

from routers.token_verdict import router as _token_verdict_router
import routers.token_verdict as _tv_mod

_wired = False
for _attr in ("engine", "_engine"):
    _eng = getattr(_tv_mod, _attr, None)
    if _eng is not None and hasattr(_eng, "mlx_runner"):
        _eng.mlx_runner = _qwen3_mlx_verdict_runner
        _wired = True
        break

if not _wired:
    try:
        import services.token_verdict_engine as _tv_eng_mod
        for _attr in ("engine", "_engine", "default_engine"):
            _eng = getattr(_tv_eng_mod, _attr, None)
            if _eng is not None and hasattr(_eng, "mlx_runner"):
                _eng.mlx_runner = _qwen3_mlx_verdict_runner
                _wired = True
                break
    except Exception:
        pass

import sys as _sys; print("token-verdict mlx_runner wired:", _wired, file=_sys.stderr)
if not _wired and hasattr(_tv_mod, "_get_engine"):
    _orig_get_engine = _tv_mod._get_engine
    def _wired_get_engine(*args, **kwargs):
        _inst = _orig_get_engine(*args, **kwargs)
        if _inst is not None and getattr(_inst, "mlx_runner", None) is None:
            _inst.mlx_runner = _qwen3_mlx_verdict_runner
        return _inst
    _tv_mod._get_engine = _wired_get_engine
    _wired = True
app.include_router(_token_verdict_router)
# === MCP_SERVER_INTEGRATION_START ===
import base64 as _mcp_base64
import json as _mcp_json
import os as _mcp_os
from pathlib import Path as _mcp_Path
from typing import Any as _mcp_Any
Any = _mcp_Any
import httpx as _mcp_httpx
from pydantic import BaseModel as _mcp_BaseModel

_MCP_BASE_URL = _mcp_os.getenv("X402_API_BASE_URL", "http://127.0.0.1:8000").rstrip("/")
_MCP_TIMEOUT_S = float(_mcp_os.getenv("X402_MCP_TIMEOUT_S", "300"))

TOOL_ENDPOINTS: dict[str, dict[str, Any]] = {
    "sql_formatter": {"path": "/sql-formatter", "kind": "json"},
    "json_schema_repair": {"path": "/json-schema-repair", "kind": "json"},
    "markdown_table": {"path": "/markdown-table", "kind": "json"},
    "regex_extract": {"path": "/regex-extract", "kind": "json"},
    "cron_explain": {"path": "/cron-explain", "kind": "json"},
    "text_summarize": {"path": "/text-summarize", "kind": "json"},
    "prompt_optimizer": {"path": "/prompt-optimizer", "kind": "json"},
    "caption_translator": {"path": "/caption-translator", "kind": "json"},
    "hook_generator": {"path": "/hook-generator", "kind": "json"},
    "script_outline": {"path": "/script-outline", "kind": "json"},
    "seo_meta_pack": {"path": "/seo-meta-pack", "kind": "json"},
    "social_pack": {"path": "/social-pack", "kind": "json"},
    "sfx_brief": {"path": "/sfx-brief", "kind": "json"},
    "scene_prompt_3d": {"path": "/scene-prompt-3d", "kind": "json"},
    "scrape_markdown": {"path": "/scrape-markdown", "kind": "json"},
    "ocr_extract": {"path": "/ocr-extract", "kind": "multipart"},
    "media_crop_pack": {"path": "/media-crop-pack", "kind": "multipart"},
    "token_security": {"path": "/token-security", "kind": "json"},
    "base_token_verdict": {"path": "/api/v1/base/token-verdict", "kind": "json"},
    "remove_bg": {"path": "/remove-bg", "kind": "multipart"},
    "generate_9_16": {"path": "/generate-9-16", "kind": "json"},
}

def _decode_payment_required(header_val: str | None) -> _mcp_Any:
    if not header_val:
        return None
    try:
        padded = header_val + "=" * (-len(header_val) % 4)
        raw = _mcp_base64.b64decode(padded).decode("utf-8", errors="replace")
        return _mcp_json.loads(raw)
    except Exception:
        return header_val

async def call_x402_tool(
    tool_name: str,
    payload: dict[str, _mcp_Any] | None = None,
    file_path: str | None = None,
    payment_signature: str | None = None,
) -> dict[str, _mcp_Any]:
    spec = TOOL_ENDPOINTS.get(tool_name)
    if not spec:
        return {"ok": False, "retryable": False, "error": f"Unknown tool: {tool_name}"}

    headers: dict[str, str] = {}
    if payment_signature:
        headers["PAYMENT-SIGNATURE"] = payment_signature
        headers["X-PAYMENT"] = payment_signature

    url = f"{_MCP_BASE_URL}{spec['path']}"
    async with _mcp_httpx.AsyncClient(timeout=_MCP_TIMEOUT_S) as client:
        if spec["kind"] == "multipart":
            if not file_path or not _mcp_Path(file_path).is_file():
                return {
                    "ok": False,
                    "status_code": 422,
                    "retryable": False,
                    "error": "Valid local file_path is required for multipart tool",
                }
            p = _mcp_Path(file_path)
            files = {"file": (p.name, p.read_bytes(), "application/octet-stream")}
            data = {k: str(v) for k, v in (payload or {}).items()}
            resp = await client.post(url, headers=headers, data=data, files=files)
        else:
            resp = await client.post(url, headers=headers, json=payload or {})

    meta = {
        "request_id": resp.headers.get("x-request-id"),
        "path": spec["path"],
    }

    if resp.status_code == 402:
        return {
            "ok": False,
            "status_code": 402,
            "retryable": False,
            "requires_payment": True,
            "meta": meta,
            "payment_required": _decode_payment_required(resp.headers.get("payment-required")),
        }

    if resp.status_code in (400, 422):
        return {
            "ok": False,
            "status_code": resp.status_code,
            "retryable": False,
            "meta": meta,
            "error": resp.text[:1000],
        }

    if resp.status_code >= 500 or resp.status_code == 429:
        return {
            "ok": False,
            "status_code": resp.status_code,
            "retryable": True,
            "meta": meta,
            "error": resp.text[:1000],
        }

    content_type = resp.headers.get("content-type", "")
    if "application/json" in content_type:
        body: _mcp_Any = resp.json()
    else:
        body = {
            "base64_bytes": _mcp_base64.b64encode(resp.content).decode("ascii"),
            "content_type": content_type,
        }

    return {
        "ok": True,
        "status_code": resp.status_code,
        "meta": meta,
        "result": body,
    }

class _McpInvokeReq(_mcp_BaseModel):
    tool_name: str
    payload: dict[str, _mcp_Any] | None = None
    file_path: str | None = None
    payment_signature: str | None = None

@app.get("/mcp/tools")
def mcp_list_tools():
    return {"base_url": _MCP_BASE_URL, "count": len(TOOL_ENDPOINTS), "tools": TOOL_ENDPOINTS}

@app.post("/mcp/invoke")
async def mcp_invoke_tool(req: _McpInvokeReq):
    return await call_x402_tool(
        tool_name=req.tool_name,
        payload=req.payload,
        file_path=req.file_path,
        payment_signature=req.payment_signature,
    )
# === MCP_SERVER_INTEGRATION_END ===

# === X402_BAZAAR_CATALOG_START ===
@app.api_route("/.well-known/x402-bazaar.json", methods=["GET", "POST"], include_in_schema=False)
def well_known_x402_bazaar():
    pay_to = globals().get("PAY_TO", "")
    network = globals().get("NETWORK", "eip155:8453")
    tools_meta = {}
    for name, spec in TOOL_ENDPOINTS.items():
        path = spec["path"]
        kind = spec["kind"]
        price_usd = 0.0
        if "_route_price_usd" in globals():
            try:
                price_usd = float(_route_price_usd("POST", path))
            except Exception:
                price_usd = 0.0
        tools_meta[name] = {
            "path": path,
            "url": f"https://toolsagenticai.my.id{path}",
            "kind": kind,
            "payment": {
                "scheme": "exact",
                "network": network,
                "asset": "0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913",
                "amount_atomic_usd_6": str(int(round(price_usd * 1_000_000))),
                "payTo": pay_to,
            },
            "extensions": {
                "bazaar": {
                    "info": {
                        "input": {"type": "http", "method": "POST", "contentType": "multipart/form-data" if kind == "multipart" else "application/json"},
                        "output": {
                            "type": "application/json",
                            "example": {"ok": True, "result": "example output"},
                        },
                    },
                    "schema": {
                        "input": {
                            "type": "object",
                            "properties": {"file": {"type": "string", "format": "binary"}} if kind == "multipart" else {},
                            "additionalProperties": True,
                        },
                        "output": {
                            "type": "object",
                            "additionalProperties": True,
                            "example": {"ok": True, "result": "example output"},
                        },
                    },
                }
            },
        }
    return {
        "x402Version": 2,
        "extensions": {
            "bazaar": {
                "version": 1,
                "count": len(tools_meta),
                "tools": tools_meta,
            }
        },
    }
# === X402_BAZAAR_CATALOG_END ===

# === MCP_JSONRPC_ENDPOINT_START ===
@app.get("/.well-known/agent-card.json", include_in_schema=False)
def well_known_agent_card():
    return {
        "name": "Toolsagenticai",
        "url": "https://toolsagenticai.my.id",
        "mcpEndpoint": "https://toolsagenticai.my.id/mcp",
        "bazaarCatalog": "https://toolsagenticai.my.id/.well-known/x402-bazaar.json",
        "toolsCount": len(TOOL_ENDPOINTS),
    }

@app.get("/mcp")
async def mcp_get_info():
    return JSONResponse(
        status_code=200,
        content={
            "name": "Toolsagenticai",
            "transport": "jsonrpc-http",
            "endpoint": "/mcp",
            "tools_count": len(TOOL_ENDPOINTS),
        },
    )

@app.post("/mcp")
async def mcp_jsonrpc_endpoint(request: Request):
    try:
        body = await request.json()
    except Exception:
        return JSONResponse(
            status_code=400,
            content={"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}},
        )
    msg_id = body.get("id")
    method = body.get("method", "")
    params = body.get("params") or {}

    if method == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": msg_id,
            "result": {
                "protocolVersion": "2024-11-05",
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "Toolsagenticai", "version": "1.0.0"},
            },
        }
    if method == "notifications/initialized":
        return JSONResponse(status_code=202, content={})
    if method == "tools/list":
        tools_list = [
            {
                "name": name,
                "description": f"x402 endpoint {spec['path']} ({spec['kind']})",
                "inputSchema": {"type": "object", "additionalProperties": True},
            }
            for name, spec in TOOL_ENDPOINTS.items()
        ]
        return {"jsonrpc": "2.0", "id": msg_id, "result": {"tools": tools_list}}
    if method == "tools/call":
        tool_name = params.get("name", "")
        arguments = params.get("arguments") or {}
        result = await call_x402_tool(
            tool_name=tool_name,
            payload=arguments.get("payload") if isinstance(arguments, dict) and "payload" in arguments else arguments,
            file_path=arguments.get("file_path") if isinstance(arguments, dict) else None,
            payment_signature=arguments.get("payment_signature") if isinstance(arguments, dict) else None,
        )
        return {
            "jsonrpc": "2.0",
            "id": msg_id,
            "result": {
                "content": [{"type": "text", "text": _mcp_json.dumps(result)}],
                "isError": not bool(result.get("ok")),
            },
        }
    return {
        "jsonrpc": "2.0",
        "id": msg_id,
        "error": {"code": -32601, "message": f"Method not found: {method}"},
    }
# === MCP_JSONRPC_ENDPOINT_END ===
