from app.micro_model import maker_fill_probability

def test_p_fill_monotonic_distance():
    cfg={"micro_model":{"k_distance":0.2,"k_vol":8.0,"use_imbalance":False}}
    p1=maker_fill_probability(cfg,"buy",distance_bps=1,atr_pct=0.01,imbalance=0)
    p2=maker_fill_probability(cfg,"buy",distance_bps=10,atr_pct=0.01,imbalance=0)
    assert p1 > p2
