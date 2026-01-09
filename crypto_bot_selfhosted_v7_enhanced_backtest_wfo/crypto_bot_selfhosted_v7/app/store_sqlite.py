from __future__ import annotations
import os, json, sqlite3, time
from typing import Any, Dict, Optional

class SQLiteStore:
    def __init__(self, path: str):
        self.path = path
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        self.conn = sqlite3.connect(path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self._init()

    def _init(self):
        cur = self.conn.cursor()
        cur.execute("PRAGMA journal_mode=WAL;")
        cur.execute("PRAGMA synchronous=NORMAL;")
        cur.execute("""
        CREATE TABLE IF NOT EXISTS events(
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          ts REAL NOT NULL,
          level TEXT NOT NULL,
          type TEXT NOT NULL,
          message TEXT NOT NULL,
          meta_json TEXT
        );""")
        cur.execute("""
        CREATE TABLE IF NOT EXISTS trades(
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          ts TEXT NOT NULL,
          exchange TEXT NOT NULL,
          mode TEXT NOT NULL,
          symbol TEXT NOT NULL,
          side TEXT NOT NULL,
          qty REAL NOT NULL,
          price REAL NOT NULL,
          notional REAL NOT NULL,
          fee REAL NOT NULL,
          realized_pnl REAL NOT NULL,
          reason TEXT,
          meta_json TEXT
        );""")
        cur.execute("""
        CREATE TABLE IF NOT EXISTS signals(
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          created_ts REAL NOT NULL,
          symbol TEXT NOT NULL,
          action TEXT NOT NULL,
          strength REAL NOT NULL,
          reason TEXT,
          approval_id TEXT,
          status TEXT NOT NULL,
          meta_json TEXT
        );""")
        cur.execute("""
        CREATE TABLE IF NOT EXISTS snapshots(
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          ts REAL NOT NULL,
          equity REAL NOT NULL,
          open_positions INTEGER NOT NULL,
          pending_orders INTEGER NOT NULL,
          meta_json TEXT
        );""")
        self.conn.commit()

    def _j(self, d: Any) -> Optional[str]:
        if d is None:
            return None
        try:
            return json.dumps(d, ensure_ascii=False)
        except Exception:
            return None

    def event(self, level: str, typ: str, message: str, meta: Any=None) -> None:
        self.conn.execute(
            "INSERT INTO events(ts,level,type,message,meta_json) VALUES(?,?,?,?,?)",
            (time.time(), str(level), str(typ), str(message), self._j(meta)),
        )
        self.conn.commit()

    def trade(self, row: Dict[str, Any], meta: Any=None) -> None:
        self.conn.execute(
            "INSERT INTO trades(ts,exchange,mode,symbol,side,qty,price,notional,fee,realized_pnl,reason,meta_json) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                row.get("ts",""),
                row.get("exchange",""),
                row.get("mode",""),
                row.get("symbol",""),
                row.get("side",""),
                float(row.get("qty",0.0)),
                float(row.get("price",0.0)),
                float(row.get("notional",0.0)),
                float(row.get("fee",0.0)),
                float(row.get("realized_pnl",0.0)),
                str(row.get("reason","")),
                self._j(meta),
            ),
        )
        self.conn.commit()

    def signal(self, created_ts: float, symbol: str, action: str, strength: float, reason: str, approval_id: str|None, status: str, meta: Any=None) -> None:
        self.conn.execute(
            "INSERT INTO signals(created_ts,symbol,action,strength,reason,approval_id,status,meta_json) VALUES(?,?,?,?,?,?,?,?)",
            (float(created_ts), str(symbol), str(action), float(strength), str(reason), approval_id, str(status), self._j(meta)),
        )
        self.conn.commit()

    def snapshot(self, equity: float, open_positions: int, pending_orders: int, meta: Any=None) -> None:
        self.conn.execute(
            "INSERT INTO snapshots(ts,equity,open_positions,pending_orders,meta_json) VALUES(?,?,?,?,?)",
            (time.time(), float(equity), int(open_positions), int(pending_orders), self._j(meta)),
        )
        self.conn.commit()

    # ---- Queries / exports (for GUI and debugging) ----
    def list_trades(self, limit: int = 1000) -> list[dict]:
        cur = self.conn.execute("SELECT * FROM trades ORDER BY id DESC LIMIT ?", (int(limit),))
        return [dict(r) for r in cur.fetchall()][::-1]

    def list_signals(self, limit: int = 1000) -> list[dict]:
        cur = self.conn.execute("SELECT * FROM signals ORDER BY id DESC LIMIT ?", (int(limit),))
        return [dict(r) for r in cur.fetchall()][::-1]

    def list_events(self, limit: int = 1000) -> list[dict]:
        cur = self.conn.execute("SELECT * FROM events ORDER BY id DESC LIMIT ?", (int(limit),))
        return [dict(r) for r in cur.fetchall()][::-1]

    def export_trades_csv(self, path: str, limit: int = 100000) -> None:
        import csv
        rows = self.list_trades(limit=limit)
        if not rows:
            with open(path, "w", newline="", encoding="utf-8") as f:
                f.write("")
            return
        cols = list(rows[0].keys())
        with open(path, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=cols)
            w.writeheader()
            w.writerows(rows)

    def export_signals_csv(self, path: str, limit: int = 100000) -> None:
        import csv
        rows = self.list_signals(limit=limit)
        if not rows:
            with open(path, "w", newline="", encoding="utf-8") as f:
                f.write("")
            return
        cols = list(rows[0].keys())
        with open(path, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=cols)
            w.writeheader()
            w.writerows(rows)

