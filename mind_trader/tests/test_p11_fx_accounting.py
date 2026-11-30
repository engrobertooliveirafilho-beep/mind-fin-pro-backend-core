import math
import pytest

from mind_trader.app.backtest import market_core as core
from mind_trader.app.backtest import massive_cluster as cluster


def bars():
    prices=(
        [100.0]*40
        +[float(x) for x in range(101,141)]
        +[130.0,142.0]
        +[float(x) for x in range(139,79,-1)]
        +[80.0]*20
    )

    return [
        {
            "ts":f"{i:06d}",
            "open":p,
            "high":p+0.5,
            "low":p-0.5,
            "close":p,
            "volume":100
        }
        for i,p in enumerate(prices)
    ]


@pytest.fixture(params=[
    "SMA_CROSS","BREAKOUT","PULLBACK"
])
def engine(request,monkeypatch):
    data=bars()

    monkeypatch.setattr(
        core,"load_ohlcv",lambda *a,**k:data
    )

    monkeypatch.setattr(
        cluster,"load_ohlcv",lambda *a,**k:data
    )

    if request.param=="SMA_CROSS":
        fn=core.backtest_sma_cross
        params={"fast":5,"slow":21}

    elif request.param=="BREAKOUT":
        fn=cluster.backtest_breakout
        params={"lookback":20,"buffer":0}

    else:
        fn=cluster.backtest_pullback
        params={"ema":20,"pullback_depth":0.5}

    def run(**kwargs):
        return fn(
            "TEST","M15",
            initial_capital=10000,
            cost_per_trade=2,
            **params,**kwargs
        )

    return run


def test_realized_conversion_before_cash(engine):
    baseline=engine()

    converted=engine(
        pnl_converter=lambda p,t,phase:p*2
    )

    assert baseline["trades"]

    assert len(converted["trades"])==len(
        baseline["trades"]
    )

    for a,b in zip(
        baseline["trades"],converted["trades"]
    ):
        assert b["entry_ts"]==a["entry_ts"]
        assert b["exit_ts"]==a["exit_ts"]

        assert b["gross_pnl_native"]==pytest.approx(
            a["gross_pnl"]
        )

        assert b["gross_pnl"]==pytest.approx(
            a["gross_pnl"]*2
        )

        assert b["commission"]==a["commission"]==4

        assert b["pnl"]==pytest.approx(
            b["gross_pnl"]-4
        )

    reconciliation=converted[
        "financial_reconciliation"
    ]

    expected=(
        10000
        +sum(t["pnl"] for t in converted["trades"])
        -reconciliation["open_entry_commission"]
    )

    assert reconciliation["final_cash"]==pytest.approx(
        expected
    )


def test_floating_conversion_before_drawdown(engine):
    calls=[]

    def converter(p,t,phase):
        calls.append((p,t,phase))
        return p*2

    result=engine(pnl_converter=converter)

    assert any(
        phase=="BAR_CLOSE"
        for _,_,phase in calls
    )

    assert any(
        phase=="EXIT_OPEN"
        for _,_,phase in calls
    )

    equity=result["equity"]
    peak=equity[0]
    drawdown=0

    for value in equity:
        peak=max(peak,value)
        drawdown=max(drawdown,peak-value)

    assert result["metrics"]["max_drawdown"]==pytest.approx(
        drawdown
    )

    assert result["financial_reconciliation"][
        "final_equity"
    ]==equity[-1]


def test_identity_conversion(engine):
    a=engine()

    b=engine(
        pnl_converter=lambda p,t,phase:p
    )

    assert a["metrics"]==b["metrics"]
    assert a["equity"]==b["equity"]


def test_missing_required_quote_blocks(engine):
    def unavailable(p,t,phase):
        raise ValueError("FX_QUOTE_UNAVAILABLE")

    with pytest.raises(
        ValueError,match="FX_QUOTE_UNAVAILABLE"
    ):
        engine(pnl_converter=unavailable)


@pytest.mark.parametrize("invalid",[
    float("nan"),float("inf"),True,None
])
def test_invalid_conversion_blocks(engine,invalid):
    with pytest.raises(
        ValueError,match="INVALID_CONVERTED_PNL"
    ):
        engine(
            pnl_converter=lambda p,t,phase:invalid
        )


def test_sign_inversion_blocks(engine):
    with pytest.raises(
        ValueError,match="PNL_CONVERSION_SIGN_MISMATCH"
    ):
        engine(
            pnl_converter=lambda p,t,phase:-p
        )


def test_noncallable_converter_blocks(engine):
    with pytest.raises(
        ValueError,match="INVALID_PNL_CONVERTER"
    ):
        engine(pnl_converter=123)


def test_no_promotion(engine):
    result=engine(
        pnl_converter=lambda p,t,phase:p
    )

    assert result["pnl_conversion_applied"] is True
    assert result["promotion_allowed"] is False
    assert result["scientific_edge_certified"] is False
    assert result["historical_conversion_certified"] is False
    assert result["currency_conversion_verified"] is False
    assert result["broker_costs_verified"] is False
    assert result["swap_model_verified"] is False
