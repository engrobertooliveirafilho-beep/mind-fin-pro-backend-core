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

def test_p2377_causal_view_ignores_future_outcomes():
    from app.runtime.p2377_de40_regime_first_signal_router_with_xray_lifecycle import classify_event_views
    event = {"event_type":"LIQUIDITY_SWEEP_REVERSAL_UP","direction":"BUY_INFERRED","tick_volume_ratio_50":"2","body_atr":"1","range_atr":"2"}
    regime = {"regime":"RANGE","volatility":"NORMAL_VOLATILITY","score":80}
    favorable = {"post_mfe_atr":"2.0","post_mae_atr":"0.2","post_efficiency":"4.0","post_followthrough":"CONTINUATION"}
    adverse = {"post_mfe_atr":"0.1","post_mae_atr":"2.0","post_efficiency":"0.1","post_followthrough":"FAILURE"}
    a = classify_event_views(event, favorable, regime)
    b = classify_event_views(event, adverse, regime)
    assert a["lifecycle"] == b["lifecycle"]
    assert a["router"] == b["router"]
    assert a["context_score"] == b["context_score"]
    assert a["retrospective_lifecycle"] != b["retrospective_lifecycle"]

def test_p2377_paper_permission_uses_causal_score_thresholds():
    from app.runtime.p2377_de40_regime_first_signal_router_with_xray_lifecycle import paper_permission_for_score
    assert paper_permission_for_score(70) == "PAPER_CANDIDATE_ALLOWED"
    assert paper_permission_for_score(69.999) == "OBSERVE_ONLY"
    assert paper_permission_for_score(55) == "OBSERVE_ONLY"
    assert paper_permission_for_score(54.999) == "BLOCK_LOW_CONTEXT_SCORE"
    import pytest
    with pytest.raises(ValueError, match="Nonfinite"):
        paper_permission_for_score(float("nan"))
