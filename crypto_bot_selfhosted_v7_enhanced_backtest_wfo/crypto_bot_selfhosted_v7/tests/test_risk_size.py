from app.engine import RiskManager

class L:
    def warn(self,*a,**k): pass
    def info(self,*a,**k): pass

def test_size_qty_positive():
    cfg={"risk":{"risk_per_trade":0.01,"stop_atr_mult":2.0,"max_position_pct":0.2},"risk_dummy":1,
         "risk":{"risk_per_trade":0.01,"stop_atr_mult":2.0,"max_position_pct":0.2,
                 "cooldown_sec":10, "kill_switch":{"max_trades_per_day":999}}}
    # add missing nested keys used by RiskManager
    cfg["risk"]["kill_switch"]["max_trades_per_day"]=999
    rm=RiskManager({"risk":cfg["risk"]}, L())
    qty=rm.size_qty(1000, 100, 2, {}, "X")
    assert qty > 0
