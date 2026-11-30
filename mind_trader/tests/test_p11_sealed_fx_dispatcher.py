import os
import pytest
if not os.environ.get('P11_FX_AUTHORITY'):
    pytest.skip('External FX evidence required', allow_module_level=True)
if not os.environ.get('P11_FINANCIAL_AUTHORITY'):
    pytest.skip('External financial evidence required', allow_module_level=True)

import os
import json
import hashlib
from pathlib import Path
from datetime import datetime,timezone

import pytest

from mind_trader.app.backtest import massive_cluster as m

fx=Path(os.environ["P11_FX_AUTHORITY"])
financial=Path(os.environ["P11_FINANCIAL_AUTHORITY"])

fx_hash=hashlib.sha256(fx.read_bytes()).hexdigest()
financial_hash=hashlib.sha256(
    financial.read_bytes()
).hexdigest()

links=json.loads(fx.read_bytes())["links"]
instruments=json.loads(
    financial.read_bytes()
)["instruments"]

index={r["symbol"]:r for r in instruments}

def resolve(link,**overrides):
    r=index[link["symbol"]]

    args={
        "symbol":link["symbol"],
        "timeframe":link["timeframe"],
        "source_sha256":link["target_source_sha256"],
        "volume":r["volume_min"],
        "commission":2.0,
        "slippage":r["point"],
        "fx_authority_path":fx,
        "fx_authority_sha256":fx_hash,
        "assumed_fx_ask_spread":0.001
    }

    args.update(overrides)

    return m.resolve_financial_authority(
        financial,financial_hash,**args
    )

@pytest.mark.parametrize(
    "link",links,
    ids=[
        x["symbol"]+"_"+x["timeframe"]
        for x in links
    ]
)
def test_actual_financial_binding(link):
    result=resolve(link)

    assert result["fx_scenario_enabled"] is True
    assert result["promotion_allowed"] is False
    assert result["historical_conversion_certified"] is False

    import csv

    with Path(link["rates_file"]).open(
        encoding="utf-8-sig",newline=""
    ) as f:
        row=next(csv.DictReader(f))

    ts=datetime.fromtimestamp(
        int(row["target_epoch"]),timezone.utc
    ).isoformat()

    convert=result["execution_kwargs"]["pnl_converter"]

    positive=convert(100,ts,"EXIT_OPEN")
    negative=convert(-100,ts,"BAR_CLOSE")

    assert positive>0
    assert negative<0
    assert abs(negative)>=positive

    events=result["fx_events"]

    assert len(events)==2

    for event in events:
        assert event["quote_epoch"]<event["bar_open_epoch"]
        assert event["historical_conversion_certified"] is False

    assert result["execution_kwargs"]["cost_per_trade"]==2

def test_missing_quote():
    result=resolve(links[0])
    convert=result["execution_kwargs"]["pnl_converter"]

    with pytest.raises(
        ValueError,match="FX_QUOTE_UNAVAILABLE"
    ):
        convert(100,"1900-01-01T00:00:00+00:00","EXIT_OPEN")

def test_invalid_phase():
    result=resolve(links[0])
    convert=result["execution_kwargs"]["pnl_converter"]

    with pytest.raises(
        ValueError,match="INVALID_FX_EVENT_PHASE"
    ):
        convert(100,"2026-01-01","UNKNOWN")

def test_missing_authority():
    with pytest.raises(
        ValueError,match="VERIFIED_CURRENCY_CONVERSION_REQUIRED"
    ):
        resolve(links[0],fx_authority_path=None)

def test_wrong_authority_hash():
    with pytest.raises(
        ValueError,match="AUTHORITY_HASH_MISMATCH"
    ):
        resolve(links[0],fx_authority_sha256="0"*64)

def test_negative_assumed_spread():
    with pytest.raises(ValueError):
        resolve(links[0],assumed_fx_ask_spread=-1)

def test_wrong_dataset():
    with pytest.raises(
        ValueError,match="FINANCIAL_DATASET_IDENTITY_MISMATCH"
    ):
        resolve(links[0],source_sha256="0"*64)

def test_usd_compatibility():
    r=next(
        x for x in instruments
        if x["profit_currency"]=="USD"
    )

    link=r["dataset_links"][0]

    result=m.resolve_financial_authority(
        financial,financial_hash,
        symbol=r["symbol"],
        timeframe=link["timeframe"],
        source_sha256=link["source_sha256"],
        volume=r["volume_min"],
        commission=2,
        slippage=r["point"]
    )

    assert result["fx_scenario_enabled"] is False
    assert "pnl_converter" not in result["execution_kwargs"]

def test_cluster_forwarding(monkeypatch):
    calls=[]

    def fake(*args,**kwargs):
        calls.append(kwargs)
        return {"status":"BLOCKED_FINANCIAL_AUTHORITY"}

    monkeypatch.setattr(m,"run_genome_backtest",fake)

    result=m.massive_backtest_cluster(
        [{"genome_id":"TEST"}],
        fx_authority_path=str(fx),
        fx_authority_sha256=fx_hash,
        assumed_fx_ask_spread=0.001
    )

    assert len(calls)==1
    assert calls[0]["fx_authority_sha256"]==fx_hash
    assert calls[0]["assumed_fx_ask_spread"]==0.001
    assert result["blocked"]==1
