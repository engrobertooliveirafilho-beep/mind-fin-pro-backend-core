import pytest
from datetime import datetime,timedelta

from mind_trader.app.backtest import market_core as core
from mind_trader.app.backtest import massive_cluster as cluster

@pytest.fixture(params=["SMA","BREAKOUT","PULLBACK"])
def family(request,monkeypatch):
    name=request.param

    if name=="SMA":
        closes=[100]*25+[110]*12+[80]*20
        fn=core.backtest_sma_cross
        params={"fast":3,"slow":8}

    elif name=="BREAKOUT":
        closes=[100]*25+[110,115,120,125,80,75]+[75]*20
        fn=cluster.backtest_breakout
        params={"lookback":5,"buffer":0}

    else:
        closes=list(range(100,140))+[130,145,150,155]+list(range(155,175))
        fn=cluster.backtest_pullback
        params={"ema":10,"pullback_depth":0.1}

    rows=[
        {
            "ts":(
                datetime(2026,1,1)+timedelta(hours=i)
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
        core,"load_ohlcv",lambda *a,**k:rows
    )

    monkeypatch.setattr(
        cluster,"load_ohlcv",lambda *a,**k:rows
    )

    def run(**kw):
        args={
            **params,
            "initial_capital":10000,
            "cost_per_trade":2,
            "spread_points":0.4,
            "slippage_points":0.1,
            "contract_multiplier":10
        }

        args.update(kw)
        return fn("TEST","H1",**args)

    return run,rows

def test_bid_buy_uses_ask(family):
    run,rows=family
    r=run(price_reference="BID")

    assert r["trades"]

    for t in r["trades"]:
        assert t["entry"]==pytest.approx(
            rows[t["entry_index"]]["open"]+0.5
        )

def test_bid_sell_no_double_spread(family):
    run,rows=family
    r=run(price_reference="BID")

    assert r["trades"]

    for t in r["trades"]:
        assert t["exit"]==pytest.approx(
            rows[t["exit_index"]]["open"]-0.1
        )

def test_mid_backward_compatibility(family):
    run,rows=family
    r=run()

    assert r["trades"]
    assert r["price_reference"]=="ASSUMED_MID"

    for t in r["trades"]:
        assert t["entry"]==pytest.approx(
            rows[t["entry_index"]]["open"]+0.3
        )

        assert t["exit"]==pytest.approx(
            rows[t["exit_index"]]["open"]-0.3
        )

def test_bid_round_trip_cost(family):
    run,rows=family
    r=run(price_reference="BID")

    assert r["trades"]

    for t in r["trades"]:
        gross=(
            rows[t["exit_index"]]["open"]
            -rows[t["entry_index"]]["open"]
            -0.6
        )*10

        assert t["gross_pnl"]==pytest.approx(gross)
        assert t["commission"]==4
        assert t["pnl"]==pytest.approx(gross-4)

def test_bid_equity_reconciliation(family):
    run,rows=family
    r=run(price_reference="BID")
    f=r["financial_reconciliation"]

    assert f["cash_reconciled"]
    assert f["final_cash"]==pytest.approx(
        10000+sum(t["pnl"] for t in r["trades"])
        -f["open_entry_commission"]
    )

    for t in r["trades"]:
        i=t["entry_index"]

        # Immediate mark uses Bid liquidation,
        # not Bid minus another half spread.
        expected_delta=(
            rows[i]["close"]-0.1-t["entry"]
        )*10-4

        assert (
            r["equity"][i+1]-r["equity"][i]
        )==pytest.approx(expected_delta)

def test_invalid_reference_blocked(family):
    run,_=family

    with pytest.raises(ValueError):
        run(price_reference="LAST")

def test_zero_spread_equivalence(family):
    run,_=family

    a=run(price_reference="BID",spread_points=0)
    b=run(price_reference="ASSUMED_MID",spread_points=0)

    assert a["trades"]==b["trades"]
    assert a["equity"]==b["equity"]

def test_no_financial_promotion(family):
    run,_=family
    r=run(price_reference="BID")

    assert r["price_reference"]=="BID"
    assert r["broker_costs_verified"] is False
    assert r["swap_model_verified"] is False
    assert r["currency_conversion_verified"] is False
    assert r["promotion_allowed"] is False
    assert r["scientific_edge_certified"] is False
