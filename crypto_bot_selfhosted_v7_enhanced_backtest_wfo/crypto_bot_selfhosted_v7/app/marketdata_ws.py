from __future__ import annotations
import asyncio, json, time
from typing import Dict, Any, List, Optional, Callable
import threading

try:
    import websockets  # type: ignore
except Exception:
    websockets = None

class MarketDataWS:
    '''
    Lightweight WebSocket ticker cache:
      - Binance: <symbol>@ticker
      - Bybit v5 public spot: tickers.{symbol}
    Only caches last price + bid/ask if available.
    '''
    def __init__(self, cfg: dict, log: Any):
        self.cfg = cfg
        self.log = log
        self.enabled = bool(cfg.get("websocket", {}).get("enabled", True)) and websockets is not None
        self.exchange = cfg.get("exchange", "binance")
        self.reconnect_sec = int(cfg.get("websocket", {}).get("reconnect_sec", 5))
        self.symbols_max = int(cfg.get("websocket", {}).get("symbols_max", 60))

        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._symbols: List[str] = []
        self.cache: Dict[str, Dict[str, float]] = {}

    def set_symbols(self, symbols: List[str]) -> None:
        if not self.enabled:
            return
        self._symbols = symbols[: self.symbols_max]

    def start(self):
        if not self.enabled or self._thread:
            return
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()
        self.log.info("WS: started ticker cache thread")

    def stop(self):
        self._stop.set()

    def get(self, symbol: str) -> Optional[Dict[str, float]]:
        return self.cache.get(symbol)

    def _run(self):
        asyncio.run(self._main())

    async def _main(self):
        while not self._stop.is_set():
            try:
                if not self._symbols:
                    await asyncio.sleep(0.5)
                    continue
                if self.exchange == "binance":
                    await self._binance_loop()
                elif self.exchange == "bybit":
                    await self._bybit_loop()
                else:
                    await asyncio.sleep(1.0)
            except Exception as e:
                self.log.warn(f"WS: loop error: {e}")
                await asyncio.sleep(self.reconnect_sec)

    async def _binance_loop(self):
        # build combined stream url
        # wss://stream.binance.com:9443/stream?streams=btcusdt@ticker/ethusdt@ticker
        streams = []
        for sym in self._symbols:
            s = sym.replace("/", "").lower()
            streams.append(f"{s}@ticker")
        url = "wss://stream.binance.com:9443/stream?streams=" + "/".join(streams)
        async with websockets.connect(url, ping_interval=20, ping_timeout=20) as ws:
            self.log.info(f"WS: connected Binance combined stream ({len(streams)})")
            while not self._stop.is_set():
                msg = await ws.recv()
                data = json.loads(msg)
                payload = data.get("data") or {}
                # payload fields: s (symbol), c (last), b (bid), a (ask)
                s = payload.get("s")
                if not s:
                    continue
                # map back to CCXT symbol like BTC/USDT by heuristic (only for USDT)
                ccxt_sym = None
                for sym in self._symbols:
                    if sym.replace("/", "").upper() == str(s).upper():
                        ccxt_sym = sym
                        break
                if not ccxt_sym:
                    continue
                try:
                    last = float(payload.get("c"))
                    bid = float(payload.get("b"))
                    ask = float(payload.get("a"))
                    self.cache[ccxt_sym] = {"last": last, "bid": bid, "ask": ask, "ts": time.time()}
                except Exception:
                    continue

    async def _bybit_loop(self):
        # Bybit v5 public spot: wss://stream.bybit.com/v5/public/spot
        url = "wss://stream.bybit.com/v5/public/spot"
        args = []
        # topic: tickers.BTCUSDT
        for sym in self._symbols:
            s = sym.replace("/", "")
            args.append(f"tickers.{s}")
        sub = {"op": "subscribe", "args": args}
        async with websockets.connect(url, ping_interval=20, ping_timeout=20) as ws:
            await ws.send(json.dumps(sub))
            self.log.info(f"WS: connected Bybit v5 spot ({len(args)})")
            while not self._stop.is_set():
                msg = await ws.recv()
                data = json.loads(msg)
                topic = data.get("topic")
                if not topic or not topic.startswith("tickers."):
                    continue
                sym_raw = topic.split(".", 1)[1]
                ccxt_sym = None
                for sym in self._symbols:
                    if sym.replace("/", "").upper() == sym_raw.upper():
                        ccxt_sym = sym
                        break
                if not ccxt_sym:
                    continue
                arr = data.get("data") or []
                if not arr:
                    continue
                d0 = arr[0]
                try:
                    last = float(d0.get("lastPrice"))
                    bid = float(d0.get("bid1Price"))
                    ask = float(d0.get("ask1Price"))
                    self.cache[ccxt_sym] = {"last": last, "bid": bid, "ask": ask, "ts": time.time()}
                except Exception:
                    continue
