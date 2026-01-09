from __future__ import annotations
import time
from typing import Any, Dict, Optional, Tuple, Callable
import pandas as pd
try:
    import ccxt  # type: ignore
except Exception:  # pragma: no cover
    ccxt = None  # type: ignore

from .utils import safe_float, make_client_order_id, jitter_sleep_ms

class ExchangeClient:
    def _require_ccxt(self):
        if ccxt is None:
            raise RuntimeError("ccxt is not installed. Install requirements.txt (pip install -r requirements.txt).")

    def __init__(self, cfg: Dict[str, Any], log: Any, ws_cache: Any=None):
        self.cfg = cfg
        self.log = log
        self.exchange_id = cfg["exchange"]
        self.ws_cache = ws_cache
        self.ex = self._create_exchange()
        self.markets: Dict[str, Any] = {}
        self._loaded = False

    def _create_exchange(self):
        params = {
            "apiKey": self.cfg.get("api_key",""),
            "secret": self.cfg.get("api_secret",""),
            "enableRateLimit": True,
            "timeout": 20000,
        }
        if self.exchange_id == "binance":
            ex = ccxt.binance(params)
            if self.cfg.get("sandbox"):
                ex.set_sandbox_mode(True)
            return ex
        if self.exchange_id == "bybit":
            ex = ccxt.bybit(params)
            if self.cfg.get("bybit_testnet"):
                ex.urls["api"] = {
                    "public": "https://api-testnet.bybit.com",
                    "private": "https://api-testnet.bybit.com",
                }
            return ex
        raise ValueError(f"Unsupported exchange: {self.exchange_id}")

    def load_markets(self, force: bool=False) -> Dict[str, Any]:
        if self._loaded and not force:
            return self.markets
        self.markets = self.ex.load_markets()
        self._loaded = True
        return self.markets

    def _retry_call(self, fn: Callable, *args, **kwargs):
        r = self.cfg.get("execution", {}).get("retry", {})
        if not r.get("enabled", True):
            return fn(*args, **kwargs)
        max_retries = int(r.get("max_retries", 6))
        base = int(r.get("base_delay_ms", 250))
        mx = int(r.get("max_delay_ms", 5000))
        jitter = int(r.get("jitter_ms", 250))
        for i in range(max_retries+1):
            try:
                return fn(*args, **kwargs)
            except Exception as e:
                if i >= max_retries:
                    raise
                delay = min(mx, base * (2**i)) + int(jitter * (0.5 - (time.time()%1)))
                self.log.warn(f"API retry {i+1}/{max_retries} after error {type(e).__name__}: sleeping {max(50,delay)}ms")
                jitter_sleep_ms(max(50,delay))

    def fetch_ticker_cached(self, symbol: str) -> Dict[str, Any]:
        if self.ws_cache:
            d = self.ws_cache.get(symbol)
            if d and (time.time() - d.get("ts", 0.0)) < 5.0:
                return {"last": d.get("last"), "bid": d.get("bid"), "ask": d.get("ask")}
        return self._retry_call(self.ex.fetch_ticker, symbol)

    def fetch_order_book(self, symbol: str, limit: int=20) -> Dict[str, Any]:
        return self._retry_call(self.ex.fetch_order_book, symbol, limit)

    def fetch_ohlcv_df(self, symbol: str, timeframe: str, limit: int) -> pd.DataFrame:
        ohlcv = self._retry_call(self.ex.fetch_ohlcv, symbol, timeframe, None, limit)
        df = pd.DataFrame(ohlcv, columns=["ts","open","high","low","close","volume"])
        df["ts"] = pd.to_datetime(df["ts"], unit="ms", utc=True)
        for c in ["open","high","low","close","volume"]:
            df[c] = pd.to_numeric(df[c], errors="coerce")
        return df.dropna().reset_index(drop=True)

    def format_amount(self, symbol: str, amount: float) -> float:
        try:
            return float(self.ex.amount_to_precision(symbol, amount))
        except Exception:
            return amount

    def format_price(self, symbol: str, price: float) -> float:
        try:
            return float(self.ex.price_to_precision(symbol, price))
        except Exception:
            return price

    def enforce_trade_rules(self, symbol: str, side: str, qty: float, price: Optional[float]=None) -> Tuple[float, Optional[float]]:
        # Execution safe layer: enforce min amount/cost/precision/tick
        m = self.markets.get(symbol) or {}
        qty = self.format_amount(symbol, qty)
        if price is not None:
            price = self.format_price(symbol, price)

        limits_amt = (m.get("limits") or {}).get("amount") or {}
        limits_cost = (m.get("limits") or {}).get("cost") or {}
        min_amt = limits_amt.get("min")
        min_cost = limits_cost.get("min")

        if min_amt is not None:
            qty = max(qty, float(min_amt))
        if min_cost is not None and price is not None and price > 0:
            if qty * price < float(min_cost):
                qty = self.format_amount(symbol, float(min_cost) / price)

        return qty, price

    def _idempotency_params(self) -> Dict[str, Any]:
        idem = self.cfg.get("execution", {}).get("idempotency", {})
        if not idem.get("enabled", True):
            return {}
        cid = make_client_order_id(idem.get("prefix", "bot"))
        if self.exchange_id == "binance":
            return {"newClientOrderId": cid}
        if self.exchange_id == "bybit":
            return {"clientOrderId": cid}
        return {"clientOrderId": cid}

    def create_order(self, symbol: str, typ: str, side: str, amount: float, price: Optional[float]=None, params: Optional[Dict[str,Any]]=None) -> Dict[str, Any]:
        params = dict(params or {})
        params.update(self._idempotency_params())
        return self._retry_call(self.ex.create_order, symbol, typ, side, amount, price, params)

    def cancel_order(self, order_id: str, symbol: str) -> Dict[str, Any]:
        return self._retry_call(self.ex.cancel_order, order_id, symbol)

    def fetch_order(self, order_id: str, symbol: str) -> Dict[str, Any]:
        return self._retry_call(self.ex.fetch_order, order_id, symbol)

    def fetch_balance_quote(self, quote: str) -> float:
        bal = self._retry_call(self.ex.fetch_balance)
        free = bal.get("free") or {}
        total = bal.get("total") or {}
        return safe_float(free.get(quote, total.get(quote, 0.0)), 0.0)
