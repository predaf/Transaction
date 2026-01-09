from __future__ import annotations
from dataclasses import dataclass, field
from typing import Optional, Dict, Any, Tuple
import pandas as pd

from .indicators import ema, rsi, atr, donchian, regime_score
from .utils import clamp

@dataclass
class Signal:
    symbol: str
    action: str  # buy|sell|hold
    strength: float = 0.0
    reason: str = ""
    details: Dict[str, Any] = field(default_factory=dict)

class StrategyEngine:
    """
    Multi-signal rules engine (spot-friendly).
    Produces:
      - Signal(action, strength, reason)
      - details: structured explanation (components, indicator snapshot)
    """
    def __init__(self, cfg: Dict[str, Any], log: Any):
        self.cfg = cfg
        self.log = log

    def compute(self, df: pd.DataFrame, df_trend: Optional[pd.DataFrame], symbol: str) -> Signal:
        if len(df) < 80:
            return Signal(symbol, "hold", 0.0, "insufficient bars")

        close = df["close"].astype(float)
        last = float(close.iloc[-1])

        s_cfg = self.cfg.get("strategies", {}) or {}
        reasons = []
        components: Dict[str, float] = {}
        extras: Dict[str, Any] = {}

        score = 0.0

        # EMA crossover
        ec = s_cfg.get("ema_cross", {})
        if ec.get("enabled", True):
            f = ema(close, int(ec.get("fast", 12)))
            s = ema(close, int(ec.get("slow", 26)))
            cross_up = f.iloc[-2] <= s.iloc[-2] and f.iloc[-1] > s.iloc[-1]
            cross_dn = f.iloc[-2] >= s.iloc[-2] and f.iloc[-1] < s.iloc[-1]
            if cross_up:
                score += 1.0
                components["ema_cross"] = components.get("ema_cross", 0.0) + 1.0
                reasons.append("EMA cross UP")
            elif cross_dn:
                score -= 1.0
                components["ema_cross"] = components.get("ema_cross", 0.0) - 1.0
                reasons.append("EMA cross DOWN")
            extras["ema_fast"] = float(f.iloc[-1])
            extras["ema_slow"] = float(s.iloc[-1])

        # RSI reversion
        rr = s_cfg.get("rsi_reversion", {})
        r_val = None
        if rr.get("enabled", True):
            r_val = float(rsi(close, int(rr.get("period", 14))).iloc[-1])
            buy_below = float(rr.get("buy_below", 30))
            sell_above = float(rr.get("sell_above", 70))
            if r_val < buy_below:
                score += 0.8
                components["rsi_reversion"] = components.get("rsi_reversion", 0.0) + 0.8
                reasons.append(f"RSI low {r_val:.1f}")
            elif r_val > sell_above:
                score -= 0.8
                components["rsi_reversion"] = components.get("rsi_reversion", 0.0) - 0.8
                reasons.append(f"RSI high {r_val:.1f}")
            extras["rsi"] = r_val

        # Donchian breakout
        dc = s_cfg.get("donchian_breakout", {})
        if dc.get("enabled", True):
            upper, lower = donchian(df, int(dc.get("lookback", 20)))
            if last > float(upper.iloc[-2]):
                score += 0.9
                components["donchian"] = components.get("donchian", 0.0) + 0.9
                reasons.append("Donchian UP")
            elif last < float(lower.iloc[-2]):
                score -= 0.9
                components["donchian"] = components.get("donchian", 0.0) - 0.9
                reasons.append("Donchian DOWN")
            extras["donchian_upper"] = float(upper.iloc[-1])
            extras["donchian_lower"] = float(lower.iloc[-1])

        # Momentum filter
        mf = s_cfg.get("momentum_filter", {})
        if mf.get("enabled", True):
            lb = int(mf.get("lookback", 10))
            if len(close) > lb + 2:
                mom = float(close.iloc[-1] / close.iloc[-lb] - 1.0)
                th = float(mf.get("threshold", 0.01))
                extras["momentum"] = mom
                if mom > th:
                    score += 0.4
                    components["momentum"] = components.get("momentum", 0.0) + 0.4
                    reasons.append(f"Momentum +{mom*100:.2f}%")
                elif mom < -th:
                    score -= 0.4
                    components["momentum"] = components.get("momentum", 0.0) - 0.4
                    reasons.append(f"Momentum {mom*100:.2f}%")

        # Regime scoring (vol/trend)
        rg = s_cfg.get("regime", {})
        reg = None
        if rg.get("enabled", True):
            reg = float(regime_score(df, int(rg.get("atr_period", 14))))
            # reg is -1..+1-ish
            score += 0.25 * reg
            components["regime"] = components.get("regime", 0.0) + 0.25 * reg
            reasons.append(f"Regime {reg:+.2f}")
            extras["regime"] = reg

        # Trend bias via higher timeframe (optional)
        trend_bias = 0.0
        if df_trend is not None and len(df_trend) >= 80:
            t_close = df_trend["close"].astype(float)
            tf = ema(t_close, 20).iloc[-1]
            ts = ema(t_close, 50).iloc[-1]
            trend_bias = 1.0 if tf > ts else -1.0
            extras["trend_bias"] = trend_bias
            # favor trend/breakout a bit
            score += 0.20 * trend_bias
            components["trend_bias"] = components.get("trend_bias", 0.0) + 0.20 * trend_bias

        # Multi-timeframe confirmation (optional, stricter)
        mtf = s_cfg.get("mtf_confirm", {})
        if mtf.get("enabled", True) and mtf.get("require_trend_agree", True):
            if trend_bias < 0 and score > 0:
                score *= 0.55
                reasons.append("MTF dampen (trend down)")
                components["mtf_dampen"] = components.get("mtf_dampen", 0.0) - 0.0  # marker only
            if trend_bias > 0 and score < 0:
                score *= 0.55
                reasons.append("MTF dampen (trend up)")
                components["mtf_dampen"] = components.get("mtf_dampen", 0.0) - 0.0

        # Stabilize score
        raw_score = float(score)
        score = float(clamp(score, -2.0, 2.0))

        # Thresholds from config
        thr = self.cfg.get("signal_thresholds", {}) or {}
        buy_thr = float(thr.get("buy", 1.0))
        sell_thr = float(thr.get("sell", -1.0))
        if sell_thr > 0:
            sell_thr = -abs(sell_thr)
        if buy_thr < 0:
            buy_thr = abs(buy_thr)

        action = "hold"
        if score >= buy_thr:
            action = "buy"
        elif score <= sell_thr:
            action = "sell"

        details = {
            "symbol": symbol,
            "price": last,
            "score_raw": raw_score,
            "score": score,
            "buy_threshold": buy_thr,
            "sell_threshold": sell_thr,
            "components": components,
            "extras": extras,
        }
        return Signal(symbol, action, score, " | ".join(reasons) if reasons else "no_signal", details)
