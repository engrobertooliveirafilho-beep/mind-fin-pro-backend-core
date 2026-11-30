import math
import pytest

from mind_trader.app.backtest import market_core as m

@pytest.fixture
def bars(monkeypatch):
    closes=[
        10,10,10,10,10,
        9,8,9,11,13,
        15,16,14,12,10,
        8,7,9,12,15,
        17,15,12,9,7,
        8,9,10,11,12
    ]

    rows=[
        {
            "ts":f"2026-01-{i+1:02d}",
            "open":float(c+0.25),
            "close":float(c),
            "high":float(c+1),
            "low":float(c-1),
            "volume":100.0
        }
        for i,c in enumerate(closes)
    ]

    monkeypatch.setattr(
        m,"load_ohlcv",lambda *a,**k:rows
    )

    return rows

def run(**kwargs):
    params={
        "fast":2,
        "slow":4,
        "initial_capital":10000,
        "cost_per_trade":0.0
    }

    params.update(kwargs)

    return m.backtest_sma_cross(
        "TEST","D1",**params
    )

def test_next_bar_execution(bars):
    r=run()

    assert r["trades"]

    for t in r["trades"]:
        assert t["entry_signal_ts"]<t["entry_ts"]
        assert t["exit_signal_ts"]<t["exit_ts"]

        assert t["entry"]==bars[t["entry_index"]]["open"]
        assert t["exit"]==bars[t["exit_index"]]["open"]

        assert (
            bars[t["entry_index"]-1]["ts"]
            ==t["entry_signal_ts"]
        )

        assert (
            bars[t["exit_index"]-1]["ts"]
            ==t["exit_signal_ts"]
        )

def test_round_trip_commission(bars):
    r=run(cost_per_trade=2.5)

    for t in r["trades"]:
        assert t["commission"]==5
        assert t["pnl"]==pytest.approx(
            t["gross_pnl"]-5
        )

def test_cash_reconciliation(bars):
    r=run(cost_per_trade=2.5)
    f=r["financial_reconciliation"]

    assert f["cash_reconciled"]

    assert f["final_cash"]==pytest.approx(
        f["initial_capital"]
        +sum(t["pnl"] for t in r["trades"])
        -f["open_entry_commission"]
    )

def test_contract_multiplier(bars):
    a=run()
    b=run(contract_multiplier=10)

    assert len(a["trades"])==len(b["trades"])

    for x,y in zip(a["trades"],b["trades"]):
        assert y["gross_pnl"]==pytest.approx(
            x["gross_pnl"]*10
        )

def test_spread_cost(bars):
    a=run()
    b=run(spread_points=0.4)

    for x,y in zip(a["trades"],b["trades"]):
        assert y["pnl"]==pytest.approx(
            x["pnl"]-0.4
        )

def test_slippage_cost(bars):
    a=run()
    b=run(slippage_points=0.2)

    for x,y in zip(a["trades"],b["trades"]):
        assert y["pnl"]==pytest.approx(
            x["pnl"]-0.4
        )

def test_combined_costs(bars):
    a=run()

    b=run(
        spread_points=0.4,
        slippage_points=0.2,
        cost_per_trade=1,
        contract_multiplier=10
    )

    for x,y in zip(a["trades"],b["trades"]):
        assert y["pnl"]==pytest.approx(
            (x["gross_pnl"]-0.8)*10-2
        )

def test_metrics_match_ledger(bars):
    r=run(cost_per_trade=1)

    assert r["metrics"]["net_profit"]==pytest.approx(
        sum(t["pnl"] for t in r["trades"])
    )

    assert r["metrics"]["trades"]==len(r["trades"])

def test_drawdown_matches_equity(bars):
    r=run(cost_per_trade=1)
    peak=r["equity"][0]
    dd=0

    for v in r["equity"]:
        peak=max(peak,v)
        dd=max(dd,peak-v)

    assert r["metrics"]["max_drawdown"]==pytest.approx(dd)

def test_no_promotion(bars):
    r=run()

    assert r["promotion_allowed"] is False
    assert r["scientific_edge_certified"] is False
    assert r["broker_costs_verified"] is False
    assert r["swap_model_verified"] is False
    assert r["currency_conversion_verified"] is False

@pytest.mark.parametrize("params",[
    {"fast":4,"slow":2},
    {"fast":0},
    {"fast":True},
    {"initial_capital":0},
    {"cost_per_trade":-1},
    {"slippage_points":-1},
    {"spread_points":-1},
    {"contract_multiplier":0},
    {"contract_multiplier":float("nan")},
    {"spread_points":float("inf")}
])
def test_invalid_parameters(bars,params):
    with pytest.raises(ValueError):
        run(**params)

def test_no_future_signal_dependency(bars):
    a=run()

    # Alterar apenas o ultimo candle.
    bars[-1]["close"]+=1000

    b=run()

    # Nenhum sinal do ultimo candle pode gerar fill nele.
    assert a["trades"]==b["trades"]

def test_last_bar_signal_not_executed(bars):
    r=run()

    for t in r["trades"]:
        assert t["entry_signal_ts"]!=bars[-1]["ts"]
        assert t["exit_signal_ts"]!=bars[-1]["ts"]

def test_no_trade_equity(bars):
    for x in bars:
        x["open"]=10.0
        x["close"]=10.0

    r=run()

    assert r["trades"]==[]
    assert r["metrics"]["net_profit"]==0
    assert r["financial_reconciliation"]["final_cash"]==10000
