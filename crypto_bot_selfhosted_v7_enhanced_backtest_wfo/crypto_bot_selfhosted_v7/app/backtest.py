from __future__ import annotations
from dataclasses import dataclass
from typing import Dict, Any, Tuple, List
import json
import numpy as np
import pandas as pd

from .strategy import StrategyEngine
from .paper import PaperPortfolio
from .records import TradeRecorder
from .indicators import atr
from .utils import safe_float

@dataclass
class BacktestResult:
    trades: int
    win_rate: float
    total_return_pct: float
    max_dd_pct: float
    profit_factor: float
    equity_end: float
    note: str = ""

def _max_drawdown(equity: List[float]) -> float:
    if not equity: return 0.0
    peak=equity[0]; mdd=0.0
    for x in equity:
        peak=max(peak,x)
        dd=(peak-x)/max(1e-9,peak)
        mdd=max(mdd,dd)
    return mdd*100.0

def simulate(cfg: Dict[str, Any], df: pd.DataFrame, df_trend: pd.DataFrame) -> BacktestResult:
    c = json.loads(json.dumps(cfg))
    c["mode"]="paper"
    strat=StrategyEngine(c, log=type("L",(),{"info":lambda *_:None,"warn":lambda *_:None})())
    paper=PaperPortfolio(c)
    equity_curve=[]
    wins=losses=0
    gross_p=gross_l=0.0
    pos_qty=0.0
    pos_entry=0.0

    for i in range(90, len(df)-1):
        bar=df.iloc[:i+1]
        t_now=bar["ts"].iloc[-1]
        tr_slice=df_trend[df_trend["ts"]<=t_now]
        if len(tr_slice)<90: 
            continue
        last=float(bar["close"].iloc[-1])
        next_open=float(df["open"].iloc[i+1])

        prices={"X": last}
        equity_curve.append(paper.equity({"X": last}))

        sig=strat.compute(bar.assign(symbol="X"), tr_slice.assign(symbol="X"), "X")
        if sig.action=="buy" and (not paper.has_position("X")):
            a=float(atr(bar, int(c["risk"]["atr_period"])).iloc[-1])
            risk_amt=float(c["risk"]["risk_per_trade"])*paper.equity({"X":last})
            stop_dist=max(a*float(c["risk"]["stop_atr_mult"]), last*0.002)
            qty=min(risk_amt/stop_dist, float(c["risk"]["max_position_pct"])*paper.equity({"X":last})/last)
            fill, fee, aq = paper.buy("X", qty, next_open, maker=False)
            pos_qty=aq; pos_entry=fill
        elif sig.action=="sell" and paper.has_position("X"):
            fill, fee, realized, aq = paper.sell("X", paper.positions["X"].qty, next_open, maker=False)
            if realized>=0: wins+=1; gross_p+=realized
            else: losses+=1; gross_l+=-realized
            pos_qty=0.0; pos_entry=0.0

    eq_end=paper.equity({"X": float(df["close"].iloc[-1])})
    eq0=float(c["paper"]["initial_cash_quote"])
    ret=(eq_end/max(1e-9,eq0)-1)*100.0
    trades=wins+losses
    win_rate=(wins/trades)*100.0 if trades else 0.0
    pf=(gross_p/gross_l) if gross_l>1e-9 else (float("inf") if gross_p>0 else 0.0)
    return BacktestResult(trades, win_rate, ret, _max_drawdown(equity_curve), pf, eq_end)

def walk_forward_optimize(cfg: Dict[str, Any], df: pd.DataFrame, df_trend: pd.DataFrame) -> Dict[str, Any]:
    # Simple WFO: grid-search a small set of params on TRAIN, select best profit_factor, validate on TEST.
    auto=cfg.get("auto_opt", {})
    wf=auto.get("walk_forward", {})
    train_frac=float(wf.get("train_frac", 0.7))
    n=len(df)
    cut=int(n*train_frac)
    df_tr=df.iloc[:cut].copy()
    df_te=df.iloc[cut:].copy()
    df_tr_trend=df_trend[df_trend["ts"]<=df_tr["ts"].iloc[-1]].copy()
    df_te_trend=df_trend[df_trend["ts"]>=df_te["ts"].iloc[0]].copy()
    cand=wf.get("candidates", {})
    best=None
    best_cfg=None
    for fast in cand.get("ema_fast",[12]):
        for slow in cand.get("ema_slow",[26]):
            if slow<=fast: 
                continue
            for rb in cand.get("rsi_buy",[30]):
                for rs in cand.get("rsi_sell",[70]):
                    c=json.loads(json.dumps(cfg))
                    c["strategies"]["ema_cross"]["fast"]=fast
                    c["strategies"]["ema_cross"]["slow"]=slow
                    c["strategies"]["rsi_reversion"]["buy_below"]=rb
                    c["strategies"]["rsi_reversion"]["sell_above"]=rs
                    r_tr=simulate(c, df_tr, df_tr_trend)
                    score = (r_tr.profit_factor if np.isfinite(r_tr.profit_factor) else 0.0) + 0.02*r_tr.total_return_pct - 0.02*r_tr.max_dd_pct
                    if (best is None) or (score>best):
                        best=score; best_cfg=c
    if not best_cfg:
        return cfg
    # Validate
    r_te=simulate(best_cfg, df_te, df_te_trend if len(df_te_trend)>90 else df_trend)
    best_cfg["_auto_opt_note"]=f"WFO: test ret={r_te.total_return_pct:.2f}% dd={r_te.max_dd_pct:.2f}% pf={r_te.profit_factor:.2f}"
    return best_cfg
