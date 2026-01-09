from __future__ import annotations
import time, uuid
from dataclasses import dataclass, field
from typing import Dict, Any, Optional, List

@dataclass
class Approval:
    id: str
    created_ts: float
    symbol: str
    side: str
    qty: float
    price_ref: float
    reason: str
    meta: Dict[str, Any] = field(default_factory=dict)
    status: str = "pending"  # pending|approved|rejected|expired|executed
    decided_ts: Optional[float] = None
    decided_by: Optional[str] = None

class ApprovalQueue:
    def __init__(self, timeout_sec: int = 300):
        self.timeout_sec = int(timeout_sec)
        self._items: Dict[str, Approval] = {}

    def create(self, symbol: str, side: str, qty: float, price_ref: float, reason: str, meta: Dict[str, Any] | None = None) -> Approval:
        a = Approval(
            id=str(uuid.uuid4()),
            created_ts=time.time(),
            symbol=symbol,
            side=side,
            qty=float(qty),
            price_ref=float(price_ref),
            reason=str(reason),
            meta=dict(meta or {}),
        )
        self._items[a.id] = a
        return a

    def get(self, approval_id: str) -> Optional[Approval]:
        self.expire_old()
        return self._items.get(approval_id)

    def list(self, status: str | None = None) -> List[Approval]:
        self.expire_old()
        items=list(self._items.values())
        if status:
            items=[a for a in items if a.status==status]
        items.sort(key=lambda a: a.created_ts, reverse=True)
        return items

    def expire_old(self) -> None:
        now=time.time()
        for a in list(self._items.values()):
            if a.status=="pending" and (now - a.created_ts) >= self.timeout_sec:
                a.status="expired"
                a.decided_ts=now
                a.decided_by="system"

    def approve(self, approval_id: str, by: str="api") -> bool:
        self.expire_old()
        a=self._items.get(approval_id)
        if not a or a.status!="pending":
            return False
        a.status="approved"
        a.decided_ts=time.time()
        a.decided_by=by
        return True

    def reject(self, approval_id: str, by: str="api") -> bool:
        self.expire_old()
        a=self._items.get(approval_id)
        if not a or a.status!="pending":
            return False
        a.status="rejected"
        a.decided_ts=time.time()
        a.decided_by=by
        return True

    def mark_executed(self, approval_id: str, by: str="engine") -> None:
        a=self._items.get(approval_id)
        if not a:
            return
        a.status="executed"
        a.decided_ts=time.time()
        a.decided_by=by
