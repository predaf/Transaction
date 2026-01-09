from __future__ import annotations
from typing import Optional
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

def create_app(engine) -> FastAPI:
    app = FastAPI(title="Local Bot Control API", version="7")

    class ByReq(BaseModel):
        by: str = "api"

    @app.get("/status")
    def status():
        m = engine.metrics.state
        return {
            "exchange": engine.cfg.get("exchange"),
            "mode": engine.cfg.get("mode"),
            "quote_asset": engine.cfg.get("quote_asset"),
            "equity": float(m.equity),
            "open_positions": int(m.open_positions),
            "pending_orders": int(m.pending_orders),
            "halted": bool(engine.halted),
            "entries_paused": bool(engine.pause_entries),
            "watchdog_paused": bool(engine.watchdog.is_paused()),
            "watchdog_seconds_left": int(engine.watchdog.seconds_left()),
            "market_guard_tripped": bool(engine.market_guard.is_tripped()) if getattr(engine, "market_guard", None) else False,
            "market_guard_seconds_left": int(engine.market_guard.seconds_left()) if getattr(engine, "market_guard", None) else 0,
        }

    
    @app.get("/signals/latest")
    def signals_latest():
        fn = getattr(engine, "get_signals_latest", None)
        if not fn:
            return []
        return fn()

    @app.get("/signals/history")
    def signals_history(limit: int = 200):
        fn = getattr(engine, "get_signals_history", None)
        if not fn:
            return []
        return fn(limit=limit)

    @app.get("/approvals")
    def approvals(status: Optional[str] = None):
        aq = getattr(engine, "approvals", None)
        if not aq:
            return []
        items = aq.list(status=status)
        return [
            {
                "id": a.id,
                "created_ts": a.created_ts,
                "symbol": a.symbol,
                "side": a.side,
                "qty": a.qty,
                "price_ref": a.price_ref,
                "reason": a.reason,
                "status": a.status,
                "decided_ts": a.decided_ts,
                "decided_by": a.decided_by,
                "meta": a.meta,
            } for a in items
        ]

    @app.post("/approvals/{approval_id}/approve")
    def approve(approval_id: str, req: ByReq):
        aq = getattr(engine, "approvals", None)
        if not aq or not aq.approve(approval_id, by=req.by):
            raise HTTPException(400, "Cannot approve (not found or not pending)")
        return {"ok": True}

    @app.post("/approvals/{approval_id}/reject")
    def reject(approval_id: str, req: ByReq):
        aq = getattr(engine, "approvals", None)
        if not aq or not aq.reject(approval_id, by=req.by):
            raise HTTPException(400, "Cannot reject (not found or not pending)")
        return {"ok": True}

    @app.post("/control/pause_entries")
    def pause_entries():
        engine.pause_entries = True
        return {"ok": True}

    @app.post("/control/resume_entries")
    def resume_entries():
        engine.pause_entries = False
        return {"ok": True}

    @app.post("/control/panic_stop")
    def panic_stop():
        engine.halted = True
        try:
            engine.close_all(reason="panic_stop")
        except Exception:
            pass
        return {"ok": True}

    @app.post("/control/stop")
    def stop():
        engine.stop()
        return {"ok": True}

    return app
