from __future__ import annotations

import json
import time
import uuid
from collections import defaultdict, deque
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass
class Quote:
    quote_id: str
    path: str
    tier: str
    base_usd: float
    multiplier: float
    amount_usd: float
    settlement_asset: str
    settlement_amount: float
    expires_at: float


class PricingEngine:
    def __init__(self, config_path: str = "config/pricing_tiers.json") -> None:
        self.config_path = Path(config_path)
        self.config = json.loads(self.config_path.read_text(encoding="utf-8"))
        self._endpoint_to_tier: dict[str, tuple[str, dict[str, Any]]] = {}
        for tier_name, tier_cfg in self.config.get("tiers", {}).items():
            for ep in tier_cfg.get("endpoints", []):
                self._endpoint_to_tier[ep] = (tier_name, tier_cfg)

        win = int(self.config.get("global_guardrails", {}).get("latency_window_samples", 20))
        self._latencies: dict[str, deque[float]] = defaultdict(lambda: deque(maxlen=win))
        self._quotes: dict[str, Quote] = {}

    def record_latency(self, path: str, latency_s: float) -> None:
        if latency_s > 0:
            self._latencies[path].append(latency_s)

    def _cleanup_expired(self, now: float) -> None:
        expired = [qid for qid, q in self._quotes.items() if q.expires_at <= now]
        for qid in expired:
            self._quotes.pop(qid, None)

    def _compute_multiplier(
        self,
        path: str,
        payload_meta: dict[str, Any] | None,
        metrics: dict[str, Any] | None,
    ) -> float:
        guard = self.config.get("global_guardrails", {})
        min_m = float(guard.get("min_multiplier", 0.75))
        max_m = float(guard.get("max_multiplier", 2.0))
        queue_thresh = max(1, int(guard.get("load_queue_threshold", 4)))

        meta = payload_meta or {}
        m = metrics or {}

        queue_depth = int(m.get("queue_depth", 0))
        load_mult = 1.0 + max(0, queue_depth - queue_thresh) * 0.1

        payload_bytes = int(meta.get("payload_bytes", 0))
        size_mult = 1.0 + min(0.25, payload_bytes / 200_000)

        lat_mult = 1.0
        samples = list(self._latencies.get(path, ()))
        expected_s = float(m.get("expected_latency_s", 0.0))
        if samples and expected_s > 0:
            avg_lat = sum(samples) / len(samples)
            if avg_lat > expected_s * 1.5:
                lat_mult = 1.15

        raw = load_mult * size_mult * lat_mult
        return max(min_m, min(max_m, round(raw, 4)))

    def get_quote(
        self,
        path: str,
        payload_meta: dict[str, Any] | None = None,
        metrics: dict[str, Any] | None = None,
    ) -> Quote:
        now = time.time()
        self._cleanup_expired(now)

        tier_name, tier_cfg = self._endpoint_to_tier.get(
            path,
            ("T1_light", self.config["tiers"]["T1_light"]),
        )
        base_usd = float(tier_cfg["base_usd"])
        floor_usd = float(tier_cfg["floor_usd"])
        cap_usd = float(tier_cfg["cap_usd"])

        mult = self._compute_multiplier(path, payload_meta, metrics)
        amount_usd = max(floor_usd, min(cap_usd, round(base_usd * mult, 6)))

        usd_per_unit = float(self.config.get("usd_per_settlement_unit", 1.0)) or 1.0
        settlement_amount = round(amount_usd / usd_per_unit, 6)

        ttl = int(self.config.get("quote_ttl_seconds", 45))
        quote = Quote(
            quote_id=uuid.uuid4().hex[:16],
            path=path,
            tier=tier_name,
            base_usd=base_usd,
            multiplier=mult,
            amount_usd=amount_usd,
            settlement_asset=str(self.config.get("settlement_asset", "USDC")),
            settlement_amount=settlement_amount,
            expires_at=now + ttl,
        )
        self._quotes[quote.quote_id] = quote
        return quote

    def verify_and_consume_quote(self, quote_id: str, path: str) -> Quote | None:
        now = time.time()
        self._cleanup_expired(now)
        q = self._quotes.get(quote_id)
        if not q or q.path != path or q.expires_at <= now:
            return None
        return self._quotes.pop(quote_id, None)
