from __future__ import annotations
from dataclasses import dataclass
from typing import List, Dict, Any
import csv

@dataclass
class TradeRecord:
    ts: str
    exchange: str
    mode: str
    symbol: str
    side: str
    qty: float
    price: float
    notional: float
    fee: float
    reason: str
    realized_pnl: float = 0.0

class TradeRecorder:
    def __init__(self):
        self.trades: List[TradeRecord] = []

    def add(self, tr: TradeRecord):
        self.trades.append(tr)

    def export_csv(self, path: str) -> None:
        cols = ["ts","exchange","mode","symbol","side","qty","price","notional","fee","reason","realized_pnl"]
        with open(path, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f); w.writerow(cols)
            for t in self.trades:
                w.writerow([t.ts,t.exchange,t.mode,t.symbol,t.side,f"{t.qty:.10f}",f"{t.price:.10f}",
                            f"{t.notional:.10f}",f"{t.fee:.10f}",t.reason,f"{t.realized_pnl:.10f}"])

    def to_list(self, limit: int=5000) -> List[Dict[str, Any]]:
        out=[]
        for t in self.trades[-limit:]:
            out.append(t.__dict__)
        return out

    @staticmethod
    def from_list(items: List[Dict[str, Any]]) -> "TradeRecorder":
        r=TradeRecorder()
        for it in items:
            r.add(TradeRecord(**it))
        return r
