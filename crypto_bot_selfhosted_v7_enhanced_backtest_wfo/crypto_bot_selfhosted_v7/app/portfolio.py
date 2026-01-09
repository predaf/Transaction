from __future__ import annotations
from typing import Dict, List, Any, Optional
import numpy as np
import pandas as pd

def corr_ok(cfg: dict, candidate: str, open_symbols: List[str], returns_map: Dict[str, np.ndarray]) -> bool:
    filt = cfg.get("risk", {}).get("portfolio", {}).get("correlation_filter", {})
    if not filt.get("enabled", True):
        return True
    max_corr = float(filt.get("max_corr", 0.80))
    r_c = returns_map.get(candidate)
    if r_c is None or len(r_c) < 20:
        return True
    for sym in open_symbols:
        r_o = returns_map.get(sym)
        if r_o is None or len(r_o) < 20:
            continue
        n = min(len(r_c), len(r_o))
        if n < 20:
            continue
        c = np.corrcoef(r_c[-n:], r_o[-n:])[0,1]
        if np.isfinite(c) and abs(c) > max_corr:
            return False
    return True
