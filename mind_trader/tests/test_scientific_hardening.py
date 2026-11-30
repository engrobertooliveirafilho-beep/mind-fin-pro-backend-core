import importlib
import math
import pytest

PREFIX="mind_trader.app."

@pytest.fixture(params=[
    "p1516_multi_family_combo_backtest_executor.engine",
    "p156_p1510_real_edge_research_runtime.engine"
])
def mc(request):
    return importlib.import_module(
        PREFIX+request.param
    ).monte_carlo

def test_bootstrap_is_not_degenerate(mc):
    r=mc([3,-2,4,-1,2,-3]*5)

    assert r["sims"]==1000
    assert r["return_stddev"]>0
    assert r["block_size"]>=2
    assert r["p95_drawdown"]>=0
    assert r["method"]=="CIRCULAR_MOVING_BLOCK_BOOTSTRAP"

def test_deterministic_bootstrap(mc):
    trades=[1,-2,3,-4,5]*6
    assert mc(trades)==mc(trades)

def test_negative_series_rejected(mc):
    r=mc([-1,-2,-3]*10)
    assert r["bootstrap_positive"] is False
    assert r["q05_return"]<0
    assert r["approved"] is False

def test_positive_series_not_promoted(mc):
    r=mc([1,2,3]*10)
    assert r["bootstrap_positive"] is True
    assert r["approved"] is False
    assert r["promotion_allowed"] is False
    assert r["scientific_edge_certified"] is False

def test_insufficient_trades(mc):
    assert mc([1,2])["approved"] is False

@pytest.mark.parametrize("bad",[
    float("nan"),float("inf"),"1",True,None
])
def test_invalid_pnl_rejected(mc,bad):
    r=mc([1]*30+[bad])
    assert r["reason"]=="INVALID_PNL"
    assert r["approved"] is False

def test_empty_input(mc):
    assert mc([])["approved"] is False

def test_no_mutation(mc):
    trades=[3,-2,1]*10
    original=trades[:]
    mc(trades)
    assert trades==original

def test_video_wf_proxy_blocked():
    m=importlib.import_module(
        PREFIX+"p1621l_video_strategy_wf_mc.engine"
    )

    r=m.walk_forward({
        "backtest_metrics":{
            "profit_factor":999,
            "trades":9999
        },
        "promotion_allowed":True
    })

    assert r["walk_forward_windows"]==0
    assert r["walk_forward_status"]=="WALK_FORWARD_REJECTED"
    assert r["promotion_allowed"] is False

def test_video_mc_proxy_blocked():
    m=importlib.import_module(
        PREFIX+"p1621l_video_strategy_wf_mc.engine"
    )

    r=m.monte_carlo({
        "backtest_metrics":{
            "profit_factor":999,
            "max_drawdown":0
        }
    })

    assert r["monte_carlo_runs"]==0
    assert r["monte_carlo_status"]=="MONTE_CARLO_REJECTED"

def test_autonomous_wf_proxy_blocked():
    m=importlib.import_module(
        PREFIX+"p16_autonomous_research_runtime.engine"
    )

    r=m.walk_forward_dispatcher([
        {"profit_factor":999,"trades":9999}
    ])[0]

    assert r["walk_forward_windows"]==0
    assert r["promotion_allowed"] is False

def test_autonomous_mc_proxy_blocked():
    m=importlib.import_module(
        PREFIX+"p16_autonomous_research_runtime.engine"
    )

    r=m.monte_carlo_dispatcher([
        {"profit_factor":999,"max_drawdown":0}
    ])[0]

    assert r["monte_carlo_runs"]==0
    assert r["scientific_edge_certified"] is False
