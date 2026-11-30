import pytest
from datetime import datetime,timedelta
from mind_trader.app.backtest import massive_cluster as m

@pytest.fixture(params=["BREAKOUT","PULLBACK"])
def family(request,monkeypatch):
    name=request.param

    if name=="BREAKOUT":
        closes=(
            [100]*25
            +[110,115,120,125,80,75]
            +[75]*20
        )

        fn=m.backtest_breakout
        params={"lookback":5,"buffer":0}

    else:
        closes=(
            list(range(100,140))
            +[130,145,150,155]
            +list(range(155,175))
        )

        fn=m.backtest_pullback
        params={"ema":10,"pullback_depth":0.1}

    rows=[
        {
            "ts":(
                datetime(2026,1,1)
                +timedelta(hours=i)
            ).isoformat(),
            "open":float(c)+0.25,
            "high":float(c)+1,
            "low":float(c)-1,
            "close":float(c),
            "volume":100.0
        }
        for i,c in enumerate(closes)
    ]

    monkeypatch.setattr(
        m,"load_ohlcv",lambda *a,**k:rows
    )

    def run(**kw):
        args={
            **params,
            "initial_capital":10000,
            "cost_per_trade":0
        }

        args.update(kw)
        return fn("TEST","H1",**args)

    return run,rows

def test_next_open(family):
    run,rows=family
    r=run()

    assert r["trades"]

    for t in r["trades"]:
        for side in ("entry","exit"):
            i=t[side+"_index"]

            assert t[side]==rows[i]["open"]
            assert t[side+"_signal_ts"]==rows[i-1]["ts"]
            assert t[side+"_ts"]==rows[i]["ts"]

def test_commission(family):
    run,_=family
    r=run(cost_per_trade=2.5)

    assert r["trades"]

    for t in r["trades"]:
        assert t["commission"]==5
        assert t["pnl"]==pytest.approx(t["gross_pnl"]-5)

def test_combined_costs(family):
    run,_=family

    a=run()
    b=run(
        contract_multiplier=10,
        spread_points=0.4,
        slippage_points=0.2,
        cost_per_trade=1
    )

    assert len(a["trades"])==len(b["trades"])>0

    for x,y in zip(a["trades"],b["trades"]):
        assert y["pnl"]==pytest.approx(
            (x["gross_pnl"]-0.8)*10-2
        )

def test_cash_reconciliation(family):
    run,_=family
    r=run(cost_per_trade=3)
    f=r["financial_reconciliation"]

    assert f["cash_reconciled"]

    assert f["final_cash"]==pytest.approx(
        f["initial_capital"]
        +sum(t["pnl"] for t in r["trades"])
        -f["open_entry_commission"]
    )

def test_drawdown(family):
    run,_=family
    r=run(cost_per_trade=3)
    peak=r["equity"][0]
    dd=0

    for value in r["equity"]:
        peak=max(peak,value)
        dd=max(dd,peak-value)

    assert r["metrics"]["max_drawdown"]==pytest.approx(dd)

def test_metrics_reconciliation(family):
    run,_=family
    r=run()

    assert r["metrics"]["trades"]==len(r["trades"])

    assert r["metrics"]["net_profit"]==pytest.approx(
        sum(t["pnl"] for t in r["trades"])
    )

def test_future_close_does_not_change_fills(family):
    run,rows=family
    a=run()

    rows[-1]["close"]+=10000

    b=run()

    assert a["trades"]==b["trades"]

def test_promotion_blocked(family):
    run,_=family
    r=run()

    assert r["production"]=="BLOCKED"
    assert r["edge_claim"]=="NONE"
    assert r["promotion_allowed"] is False
    assert r["scientific_edge_certified"] is False
    assert r["broker_costs_verified"] is False
    assert r["swap_model_verified"] is False
    assert r["currency_conversion_verified"] is False

@pytest.mark.parametrize("params",[
    {"cost_per_trade":-1},
    {"spread_points":-1},
    {"slippage_points":-1},
    {"contract_multiplier":0},
    {"contract_multiplier":float("nan")},
    {"initial_capital":0}
])
def test_invalid_financial_parameters(family,params):
    run,_=family

    with pytest.raises(ValueError):
        run(**params)

def test_no_trade(family):
    run,rows=family

    for row in rows:
        row.update(
            open=100.0,close=100.0,
            high=101.0,low=99.0
        )

    r=run()

    assert r["trades"]==[]
    assert r["financial_reconciliation"]["final_cash"]==10000

def test_duplicate_timestamp_blocked(family):
    run,rows=family
    rows[1]["ts"]=rows[0]["ts"]

    with pytest.raises(ValueError):
        run()
