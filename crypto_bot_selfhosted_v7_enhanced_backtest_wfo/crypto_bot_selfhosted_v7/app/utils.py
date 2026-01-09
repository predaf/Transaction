from __future__ import annotations
import os, time, math, json, random, logging, traceback
from typing import Any, Dict, Optional
import queue

def now_utc_iso() -> str:
    import pandas as pd
    return pd.Timestamp.utcnow().isoformat()

def safe_float(x: Any, default: float=float("nan")) -> float:
    try:
        if x is None: return default
        return float(x)
    except Exception:
        return default

def clamp(x: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, x))

class UILogger:
    def __init__(self):
        self.q: "queue.Queue[str]" = queue.Queue()

    def _push(self, level: str, msg: str) -> None:
        ts = time.strftime("%Y-%m-%d %H:%M:%S")
        self.q.put(f"[{level}] {ts}  {msg}")

    def info(self, msg: str) -> None: self._push("INFO", msg)
    def warn(self, msg: str) -> None: self._push("WARN", msg)
    def error(self, msg: str) -> None: self._push("ERROR", msg)

    def exception(self, e: BaseException) -> None:
        self.error("Exception: " + repr(e))
        self.q.put(traceback.format_exc())

class CompositeLogger:
    def __init__(self, ui: UILogger, file_logger: logging.Logger):
        self.ui = ui
        self.f = file_logger
    def info(self, msg: str) -> None: self.ui.info(msg); self.f.info(msg)
    def warn(self, msg: str) -> None: self.ui.warn(msg); self.f.warning(msg)
    def error(self, msg: str) -> None: self.ui.error(msg); self.f.error(msg)
    def exception(self, e: BaseException) -> None: self.ui.exception(e); self.f.exception(e)

def setup_file_logger(log_path: str) -> logging.Logger:
    logger = logging.getLogger("bot")
    logger.setLevel(logging.INFO)
    logger.handlers.clear()
    logger.propagate = False
    os.makedirs(os.path.dirname(log_path), exist_ok=True)
    fh = logging.FileHandler(log_path, encoding="utf-8")
    fmt = logging.Formatter("%(asctime)s [%(levelname)s] %(message)s")
    fh.setFormatter(fmt)
    logger.addHandler(fh)
    return logger

def jitter_sleep_ms(ms: int) -> None:
    time.sleep(max(0.0, ms/1000.0))

def make_client_order_id(prefix: str) -> str:
    # 36-ish chars, exchange safe, unique enough
    r = random.randint(10**7, 10**8-1)
    return f"{prefix}-{int(time.time()*1000)}-{r}"
