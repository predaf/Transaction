from __future__ import annotations
import math
from typing import Any, Dict
from .utils import clamp

def orderbook_metrics(ob: Dict[str, Any], depth: int = 10) -> Dict[str, float]:
    bids = (ob.get("bids") or [])[:depth]
    asks = (ob.get("asks") or [])[:depth]
    if not bids or not asks:
        return {"bid": float("nan"), "ask": float("nan"), "mid": float("nan"), "spread_bps": float("nan"), "imbalance": 0.0}
    bid = float(bids[0][0]); ask = float(asks[0][0])
    mid = (bid + ask) / 2.0 if (bid > 0 and ask > 0) else float("nan")
    spread_bps = ((ask - bid) / bid) * 10_000 if bid > 0 else float("nan")
    bid_vol = sum(float(x[1]) for x in bids)
    ask_vol = sum(float(x[1]) for x in asks)
    denom = bid_vol + ask_vol
    imbalance = (bid_vol - ask_vol) / denom if denom > 0 else 0.0
    return {"bid": bid, "ask": ask, "mid": mid, "spread_bps": spread_bps, "imbalance": imbalance}

def maker_fill_probability(cfg: Dict[str, Any], side: str, distance_bps: float, atr_pct: float, imbalance: float) -> float:
    mm = cfg["micro_model"]
    k_d = float(mm["k_distance"]); k_v = float(mm["k_vol"])
    p = math.exp(-k_d * max(0.0, distance_bps))
    p *= math.exp(-k_v * max(0.0, atr_pct))
    if bool(mm.get("use_imbalance", True)):
        bias = 1.0 + 0.25 * (imbalance if side.lower()=="buy" else -imbalance)
        p *= clamp(bias, 0.75, 1.25)
    return float(clamp(p, 0.0, 1.0))

def expected_market_slippage_bps(ob: Dict[str, Any], side: str, qty: float, depth: int = 20) -> float:
    # Estimate slippage vs top-of-book for a market order consuming depth.
    # Returns bps relative to best price (bid for sell, ask for buy).
    bids = (ob.get("bids") or [])[:depth]
    asks = (ob.get("asks") or [])[:depth]
    if side.lower() == "buy":
        book = asks
        if not book: return float("nan")
        best = float(book[0][0])
    else:
        book = bids
        if not book: return float("nan")
        best = float(book[0][0])
    remaining = qty
    cost = 0.0
    filled = 0.0
    for px, amt in book:
        px = float(px); amt = float(amt)
        take = min(remaining, amt)
        cost += take * px
        filled += take
        remaining -= take
        if remaining <= 1e-12:
            break
    if filled <= 0: 
        return float("nan")
    avg = cost / filled
    if best <= 0:
        return float("nan")
    if side.lower() == "buy":
        return (avg - best) / best * 10_000
    else:
        return (best - avg) / best * 10_000
