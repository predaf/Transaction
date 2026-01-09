from __future__ import annotations
import time
import threading
from dataclasses import dataclass, field
from typing import Dict, Any, Deque, Optional
from collections import deque

try:
    from prometheus_client import Gauge, Counter, start_http_server, CollectorRegistry
except Exception:  # optional dependency
    Gauge = Counter = start_http_server = None
    CollectorRegistry = None

# Process-level singleton so repeated Start/Stop in GUI does not raise
# "Duplicated timeseries" or bind errors for the same port.
_PROM_LOCK = threading.Lock()
_PROM_CTX: Dict[str, Any] = {
    "started": False,
    "port": None,
    "registry": None,
    "gauges": {},
    "counters": {},
}

@dataclass
class MetricsState:
    equity: float = 0.0
    realized_pnl: float = 0.0
    fees: float = 0.0
    open_positions: int = 0
    pending_orders: int = 0
    errors_total: int = 0
    trades_total: int = 0
    last_update_ts: float = 0.0
    equity_history: Deque = field(default_factory=lambda: deque(maxlen=2000))

class Metrics:
    def __init__(self, cfg: Dict[str, Any], log: Any):
        self.cfg = cfg
        self.log = log
        self.state = MetricsState()

        self._enabled = bool((cfg.get("metrics", {}) or {}).get("enabled", True))
        prom_cfg = (cfg.get("metrics", {}) or {}).get("prometheus", {}) or {}
        self._prom_enabled = bool(prom_cfg.get("enabled", False))
        self._prom_port = int(prom_cfg.get("port", 9108))
        self._prom_started = False

        self.g_equity = None
        self.g_open_positions = None
        self.g_pending = None
        self.c_errors = None
        self.c_trades = None

        if self._enabled and self._prom_enabled and start_http_server and CollectorRegistry and Gauge and Counter:
            with _PROM_LOCK:
                if _PROM_CTX["started"]:
                    # If already started, reuse the same registry (must be same port).
                    if int(_PROM_CTX["port"]) != int(self._prom_port):
                        self.log.warn(
                            f"Prometheus already started on port {_PROM_CTX['port']}; "
                            f"requested {self._prom_port}. Keeping existing exporter."
                        )
                        self._prom_started = True
                    else:
                        self._prom_started = True
                    self.g_equity = _PROM_CTX["gauges"].get("equity")
                    self.g_open_positions = _PROM_CTX["gauges"].get("open_positions")
                    self.g_pending = _PROM_CTX["gauges"].get("pending")
                    self.c_errors = _PROM_CTX["counters"].get("errors")
                    self.c_trades = _PROM_CTX["counters"].get("trades")
                else:
                    try:
                        reg = CollectorRegistry()
                        g_equity = Gauge("bot_equity", "Bot equity in quote currency", registry=reg)
                        g_open = Gauge("bot_open_positions", "Number of open positions", registry=reg)
                        g_pending = Gauge("bot_pending_orders", "Number of pending orders", registry=reg)
                        c_err = Counter("bot_errors_total", "Total errors", registry=reg)
                        c_trd = Counter("bot_trades_total", "Total trades", registry=reg)

                        start_http_server(self._prom_port, registry=reg)

                        _PROM_CTX["started"] = True
                        _PROM_CTX["port"] = int(self._prom_port)
                        _PROM_CTX["registry"] = reg
                        _PROM_CTX["gauges"] = {
                            "equity": g_equity,
                            "open_positions": g_open,
                            "pending": g_pending,
                        }
                        _PROM_CTX["counters"] = {
                            "errors": c_err,
                            "trades": c_trd,
                        }

                        self.g_equity = g_equity
                        self.g_open_positions = g_open
                        self.g_pending = g_pending
                        self.c_errors = c_err
                        self.c_trades = c_trd
                        self._prom_started = True
                        self.log.info(f"Prometheus exporter started on port {self._prom_port}")
                    except Exception as e:
                        self.log.warn(f"Prometheus exporter could not start: {e}")

    def update(self, **kwargs):
        if not self._enabled:
            return
        for k, v in kwargs.items():
            if hasattr(self.state, k):
                setattr(self.state, k, v)
        self.state.last_update_ts = time.time()
        self.state.equity_history.append((self.state.last_update_ts, float(self.state.equity)))

        if self._prom_started:
            try:
                if self.g_equity:
                    self.g_equity.set(float(self.state.equity))
                if self.g_open_positions:
                    self.g_open_positions.set(int(self.state.open_positions))
                if self.g_pending:
                    self.g_pending.set(int(self.state.pending_orders))
            except Exception:
                pass

    def inc_error(self):
        if not self._enabled:
            return
        self.state.errors_total += 1
        if self._prom_started and self.c_errors:
            try:
                self.c_errors.inc()
            except Exception:
                pass

    def inc_trade(self):
        if not self._enabled:
            return
        self.state.trades_total += 1
        if self._prom_started and self.c_trades:
            try:
                self.c_trades.inc()
            except Exception:
                pass
