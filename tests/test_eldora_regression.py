from app.runtime.p2377_de40_regime_first_signal_router_with_xray_lifecycle import classify_lifecycle,recommended_families,context_score
from app.runtime.p2380_de40_forward_paper_feedback_loop_and_pnl_tracking import direction_mult,max_dd,aggregate

def test_p2377_lifecycle_sweep_reversal():
    out=classify_lifecycle({"event_type":"LIQUIDITY_SWEEP_REVERSAL_UP","direction":"BUY_INFERRED"},{"post_mfe_atr":"1.5","post_mae_atr":"0.5","post_efficiency":"3.0","post_followthrough":"CONTINUATION"})
    assert out["lifecycle"]=="LIQUIDITY_REVERSAL_ENTRY" and out["lifecycle_score"]>=70

def test_p2377_router_families():
    out=recommended_families("TREND_UP_EXPANSION","INSTITUTIONAL_ENTRY_CONTINUATION","INSTITUTIONAL_DISPLACEMENT_UP","VOLATILITY_EXPANSION")
    assert {"TREND_FOLLOWING","PULLBACK","BREAKOUT"}.issubset(set(out["recommended_families"].split("|")))

def test_p2377_context_score_bounded():
    assert 50<context_score(80,85,{"tick_volume_ratio_50":"2","body_atr":"1","range_atr":"2"},{"post_efficiency":"3"})<=100

def test_p2380_direction_and_drawdown():
    assert direction_mult("BUY_PAPER")==1 and direction_mult("SELL_PAPER")==-1 and direction_mult("NO_DIRECTION")==0
    assert max_dd([1,-2,1])==2

def test_p2380_aggregation_observes_not_promotes():
    rows=[{"symbol":"EURUSD","timeframe":"M5","family":"PULLBACK","feedback_status":"EVALUATED","realized_r":"1","mae_r":".5","mfe_r":"2.5"} for _ in range(40)]
    out=aggregate(rows,["family","timeframe"])
    assert out[0]["feedback_decision"]=="OBSERVE_AFTER_FEEDBACK"
