from app.p1621l_video_strategy_wf_mc.engine import run, walk_forward, monte_carlo

def test_p1621l_wf_mc():
    x={
        "dataset":"d",
        "backtest_metrics":{
            "profit_factor":2,
            "trades":40,
            "max_drawdown":0.1
        },
        "promotion_allowed":True,
        "scientific_edge_certified":True
    }

    wf=walk_forward(x)

    assert wf["walk_forward_status"]=="WALK_FORWARD_REJECTED"
    assert wf["walk_forward_windows"]==0
    assert wf["validation_reason"]=="EMPIRICAL_WINDOWS_REQUIRED"
    assert wf["scientific_edge_certified"] is False
    assert wf["promotion_allowed"] is False

    mc=monte_carlo(wf)

    assert mc["monte_carlo_status"]=="MONTE_CARLO_REJECTED"
    assert mc["monte_carlo_runs"]==0
    assert mc["validation_reason"]=="OBSERVED_TRADE_LEDGER_REQUIRED"
    assert mc["scientific_edge_certified"] is False
    assert mc["promotion_allowed"] is False

def test_p1621l_run_blocks_live():
    r=run()
    assert r["STATUS"]=="P16.21L_VIDEO_STRATEGY_WALK_FORWARD_MONTE_CARLO_IMPLEMENTED"
    assert r["LIVE"]=="FORBIDDEN"
    assert r["REAL_ORDERS"]=="FORBIDDEN"
