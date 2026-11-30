
import sys
import json
import hashlib
from pathlib import Path
from datetime import datetime, timezone
import pytest

import os

repo=Path(__file__).resolve().parents[2]

authority_value=os.environ.get("P11_SPREAD_AUTHORITY")
finance_value=os.environ.get("P11_FINANCIAL_AUTHORITY")

if not authority_value or not finance_value:
    pytest.skip(
        "External sealed authorities required",
        allow_module_level=True
    )

authority=Path(authority_value)
finance=Path(finance_value)

from mind_trader.app.backtest import causal_financial_authority as a
from mind_trader.app.backtest import market_core as m
from mind_trader.app.backtest import massive_cluster as c

doc=json.loads(authority.read_bytes())
fin=json.loads(finance.read_bytes())

digest=hashlib.sha256(
    authority.read_bytes()
).hexdigest()

instruments={
    r["symbol"]:r for r in fin["instruments"]
}

def bind(link,**overrides):
    args={
        "symbol":link["symbol"],
        "timeframe":link["timeframe"],
        "source_sha256":link["source_sha256"],
        "point":instruments[link["symbol"]]["point"]
    }

    args.update(overrides)

    return a.bind_sealed_spread_provider(
        authority,digest,**args
    )

@pytest.mark.parametrize(
    "link",doc["datasets"],
    ids=[
        r["symbol"]+"_"+r["timeframe"]
        for r in doc["datasets"]
    ]
)
def test_actual_spread_binding(link):
    import csv

    provider,events=bind(link)

    with Path(link["scenario_file"]).open(
        encoding="utf-8-sig"
    ) as f:
        rows=list(csv.DictReader(f))

    for row in (rows[0],rows[-1]):
        timestamp=datetime.fromtimestamp(
            int(row["target_epoch"]),
            timezone.utc
        ).isoformat()

        assert provider(
            timestamp,"ENTRY_OPEN"
        )==float(row["scenario_spread_price"])

    assert len(events)==2

    for event in events:
        assert (
            event["prior_bar_epoch"]
            < event["target_epoch"]
        )

        assert event[
            "historical_execution_costs_verified"
        ] is False

def test_missing_spread():
    provider,_=bind(doc["datasets"][0])

    with pytest.raises(
        ValueError,match="SPREAD_QUOTE_UNAVAILABLE"
    ):
        provider(
            "1900-01-01T00:00:00+00:00",
            "ENTRY_OPEN"
        )

def test_wrong_dataset():
    with pytest.raises(ValueError):
        bind(
            doc["datasets"][0],
            source_sha256="0"*64
        )

def test_wrong_point():
    with pytest.raises(ValueError):
        bind(
            doc["datasets"][0],
            point=999
        )

def test_wrong_hash():
    with pytest.raises(
        ValueError,match="AUTHORITY_HASH_MISMATCH"
    ):
        a.bind_sealed_spread_provider(
            authority,"0"*64,
            symbol="EURUSD",
            timeframe="M15",
            source_sha256="0"*64,
            point=0.00001
        )

@pytest.mark.parametrize(
    "value",[-1,float("nan"),float("inf"),True]
)
def test_invalid_spread(value):
    with pytest.raises(ValueError):
        a.resolve_execution_spread(
            0,lambda *_:value,
            "2026-01-01","ENTRY_OPEN"
        )

def fixture():
    from datetime import timedelta

    start=datetime(
        2026,1,1,tzinfo=timezone.utc
    )

    prices=[
        100,100,100,100,110,120,
        130,140,130,120,110,100
    ]*12

    return [
        {
            "ts":(
                start+timedelta(minutes=15*i)
            ).isoformat(),
            "open":float(p),
            "close":float(p),
            "high":float(p)+0.1,
            "low":float(p)-0.1,
            "volume":100
        }
        for i,p in enumerate(prices)
    ]

@pytest.mark.parametrize(
    "family",["SMA","BREAKOUT","PULLBACK"]
)
@pytest.mark.parametrize(
    "reference",["BID","ASSUMED_MID"]
)
def test_dynamic_execution(
    monkeypatch,family,reference
):
    rows=fixture()

    monkeypatch.setattr(
        m,"load_ohlcv",lambda *_:rows
    )

    monkeypatch.setattr(
        c,"load_ohlcv",lambda *_:rows
    )

    if family=="SMA":
        engine=m.backtest_sma_cross
        params={"fast":2,"slow":4}
    elif family=="BREAKOUT":
        engine=c.backtest_breakout
        params={"lookback":3}
    else:
        engine=c.backtest_pullback
        params={"ema":5,"pullback_depth":0}

    events=[]

    def provider(ts,phase):
        events.append((ts,phase))
        return 0.2

    common={
        **params,
        "price_reference":reference,
        "cost_per_trade":2,
        "slippage_points":0.01
    }

    constant=engine(
        "TEST","M15",
        spread_points=0.2,
        **common
    )

    dynamic=engine(
        "TEST","M15",
        spread_provider=provider,
        **common
    )

    assert constant["trades"]
    assert events

    assert constant["trades"]==dynamic["trades"]
    assert constant["equity"]==dynamic["equity"]

    assert dynamic["spread_model"]==(
        "DYNAMIC_RESEARCH_SCENARIO"
    )

    assert dynamic["promotion_allowed"] is False

    if reference=="BID":
        assert all(
            phase=="ENTRY_OPEN"
            for _,phase in events
        )
    else:
        assert any(
            phase=="BAR_CLOSE"
            for _,phase in events
        )

    with pytest.raises(
        ValueError,match="AMBIGUOUS_SPREAD_SCENARIO"
    ):
        engine(
            "TEST","M15",
            spread_points=0.2,
            spread_provider=provider,
            **common
        )

    def missing(*_):
        raise ValueError("SPREAD_QUOTE_UNAVAILABLE")

    with pytest.raises(
        ValueError,match="SPREAD_QUOTE_UNAVAILABLE"
    ):
        engine(
            "TEST","M15",
            spread_provider=missing,
            **common
        )
