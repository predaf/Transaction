from __future__ import annotations
import numpy as np
import pandas as pd
from typing import Tuple

def ema(series: pd.Series, span: int) -> pd.Series:
    return series.ewm(span=span, adjust=False).mean()

def rsi(close: pd.Series, period: int = 14) -> pd.Series:
    delta = close.diff()
    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)
    avg_gain = gain.ewm(alpha=1/period, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1/period, adjust=False).mean()
    rs = avg_gain / (avg_loss.replace(0, np.nan))
    out = 100 - (100 / (1 + rs))
    return out.fillna(50)

def atr(df: pd.DataFrame, period: int = 14) -> pd.Series:
    high = df["high"]
    low = df["low"]
    close = df["close"]
    prev_close = close.shift(1)
    tr = pd.concat([(high - low), (high - prev_close).abs(), (low - prev_close).abs()], axis=1).max(axis=1)
    return tr.ewm(alpha=1/period, adjust=False).mean()

def donchian(df: pd.DataFrame, lookback: int = 20) -> Tuple[pd.Series, pd.Series]:
    upper = df["high"].rolling(lookback).max()
    lower = df["low"].rolling(lookback).min()
    return upper, lower

def regime_score(df: pd.DataFrame) -> str:
    # Lightweight regime detection: trend vs range
    # Use normalized EMA slope and ATR% relative to a threshold
    c = df["close"]
    if len(c) < 120:
        return "unknown"
    e20 = ema(c, 20)
    e50 = ema(c, 50)
    slope = (e20.iloc[-1] - e20.iloc[-10]) / max(1e-12, c.iloc[-1])
    a = atr(df, 14).iloc[-1]
    atr_pct = a / max(1e-12, c.iloc[-1])
    # heuristic thresholds
    if abs(slope) > 0.0035 and atr_pct > 0.008:
        return "trend"
    return "range"
