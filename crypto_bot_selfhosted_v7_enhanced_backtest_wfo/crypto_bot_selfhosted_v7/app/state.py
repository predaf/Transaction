from __future__ import annotations
import os, json
from typing import Any, Dict, Optional
from .utils import now_utc_iso

class StateManager:
    def __init__(self, cfg: dict, base_dir: str, log: Any):
        self.cfg = cfg
        self.base_dir = base_dir
        self.log = log
        self.path = os.path.join(base_dir, cfg["state"]["path"])

    def save(self, snapshot: Dict[str, Any]) -> None:
        if not self.cfg["state"].get("enable_persistence", True):
            return
        try:
            snapshot["ts"] = now_utc_iso()
            tmp = self.path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(snapshot, f, indent=2)
            os.replace(tmp, self.path)
        except Exception as e:
            self.log.exception(e)

    def load(self) -> Optional[Dict[str, Any]]:
        if not os.path.exists(self.path):
            return None
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception as e:
            self.log.exception(e)
            return None
