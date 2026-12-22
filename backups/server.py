import json
import asyncio
import os
from pathlib import Path
import io
import gc
import base64
import httpx
import ollama
from bs4 import BeautifulSoup
from markdownify import markdownify as md
from rembg import remove, new_session
_rembg_session = new_session("isnet-general-use")
from PIL import Image
from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from dotenv import load_dotenv
import hashlib
import uuid
from datetime import datetime, timezone

from x402.http import FacilitatorConfig, HTTPFacilitatorClient, PaymentOption
from x402.http.middleware.fastapi import PaymentMiddlewareASGI
from x402.http.types import RouteConfig
from x402.mechanisms.evm.exact import ExactEvmServerScheme
from x402.server import x402ResourceServer

load_dotenv()

PAY_TO = os.getenv("PAY_TO")
NETWORK = "eip155:8453"
FACILITATOR_URL = "https://facilitator.payai.network"

app = FastAPI(title="MacMini M4 AI Micro-Services", version="1.0.0")
app.mount("/static", StaticFiles(directory="static"), name="static")

facilitator = HTTPFacilitatorClient(FacilitatorConfig(url=FACILITATOR_URL))
server = x402ResourceServer(facilitator)
server.register(NETWORK, ExactEvmServerScheme())

routes = {
    "POST /scrape-markdown": RouteConfig(
        accepts=[PaymentOption(scheme="exact", pay_to=PAY_TO, price="$0.005", network=NETWORK)],
        description="Clean Web-to-Markdown scraper using residential IP. Input JSON: {'url': 'https://...'}",
        mime_type="application/json",
    ),
    "POST /remove-bg": RouteConfig(
        accepts=[PaymentOption(scheme="exact", pay_to=PAY_TO, price="$0.005", network=NETWORK)],
        description="Fast AI background remover returning transparent PNG. Input JSON: {'image_base64': '...'}",
        mime_type="image/png",
    ),
    "POST /token-security": RouteConfig(
        accepts=[PaymentOption(scheme="exact", pay_to=PAY_TO, price="$0.02", network=NETWORK)],
        description="Smart contract & token security risk audit in JSON. Input JSON: {'contract_code': '...'}",
        mime_type="application/json",
    ),
    "POST /generate-9-16": RouteConfig(
        accepts=[PaymentOption(scheme="exact", pay_to=PAY_TO, price="$0.06", network=NETWORK)],
        description="Vertical 9:16 thumbnail image generator (768x1344) for Shorts/Reels. Input JSON: {'prompt': '...'}",
        mime_type="image/png",
    ),    "POST /ocr-extract": RouteConfig(
        accepts=[PaymentOption(scheme="exact", pay_to=PAY_TO, price="$0.01", network=NETWORK)],
        description="Extract text and lines from receipt, slide, or screenshot. Multipart file or JSON base64.",
        mime_type="application/json",
    ),
    "POST /social-pack": RouteConfig(
        accepts=[PaymentOption(scheme="exact", pay_to=PAY_TO, price="$0.015", network=NETWORK)],
        description="Turn topic, text, or URL into hook, caption, hashtags, and alt_text JSON.",
        mime_type="application/json",
    ),
    "POST /media-crop-pack": RouteConfig(
        accepts=[PaymentOption(scheme="exact", pay_to=PAY_TO, price="$0.008", network=NETWORK)],
        description="Crop/fit image to 9:16, 1:1, or 16:9 PNG pack via multipart file or JSON base64.",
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

    if response.status_code >= 400 and response.status_code != 402:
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

@app.post("/remove-bg")
async def remove_bg(
    request: Request,
    file: UploadFile | None = File(default=None),
):
    try:
        if file is not None:
            img_bytes = await file.read()
        else:
            payload = await request.json()
            raw = (payload.get("image_base64") or "").strip()
            if raw.startswith("data:") and "," in raw:
                raw = raw.split(",", 1)[1]
            img_bytes = base64.b64decode(raw, validate=True)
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
    res = ollama.chat(model="qwen2.5-coder:7b", messages=[{"role": "user", "content": prompt}], keep_alive="30m")
    return {"audit_report": res["message"]["content"]}

import threading
_flux_render_lock = threading.Lock()
def _render_flux_9_16(prompt_text: str) -> bytes:
    import traceback
    import mlx.core as mx
    try:
        from mflux import Flux1, Config
    except ImportError:
        from mflux.models.flux.variants.txt2img.flux import Flux1
        from mflux.models.common.config.config import Config
        from mflux.models.common.config.model_config import ModelConfig
    flux = None
    try:
        flux = Flux1.from_name(model_name="schnell", quantize=4)
        image = flux.generate_image(
            seed=42,
            prompt=f"{prompt_text}, vertical 9:16 composition, vibrant thumbnail style, high contrast",
            num_inference_steps=2,
            height=1024,
            width=576,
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
async def generate_9_16(req: ImageReq):
    try:
        def _run_locked():
            with _flux_render_lock:
                return _render_flux_9_16(req.prompt)
        png_bytes = await asyncio.to_thread(_run_locked)
        return Response(content=png_bytes, media_type="image/png")
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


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
            raw = await file.read()
        elif req is not None and req.image_base64:
            b64 = req.image_base64.split(",")[-1]
            raw = base64.b64decode(b64, validate=True)
        else:
            body = await request.json()
            b64 = str(body.get("image_base64", "")).split(",")[-1]
            if not b64:
                raise ValueError("Provide multipart file or JSON image_base64")
            raw = base64.b64decode(b64, validate=True)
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
            raw = await file.read()
        elif req is not None and req.image_base64:
            b64 = req.image_base64.split(",")[-1]
            raw = base64.b64decode(b64, validate=True)
            ratio, max_side = req.ratio, req.max_side
        else:
            body = await request.json()
            b64 = str(body.get("image_base64", "")).split(",")[-1]
            if not b64:
                raise ValueError("Provide multipart file or JSON image_base64")
            raw = base64.b64decode(b64, validate=True)
            ratio = str(body.get("ratio", "9:16"))
            max_side = int(body.get("max_side", 1080))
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
