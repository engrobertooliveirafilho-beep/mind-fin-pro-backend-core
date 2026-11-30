import os
import pytest
if not os.environ.get('P11_FX_AUTHORITY'):
    pytest.skip('External FX evidence required', allow_module_level=True)

import hashlib
import importlib.util
import json
import os
from pathlib import Path

import pytest

module_path = Path(__file__).resolve().parents[1] / "app/backtest/causal_financial_authority.py"
spec = importlib.util.spec_from_file_location(
    "causal_financial_authority", module_path
)
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


@pytest.mark.parametrize(
    "pnl,bid,ask,direction,expected",
    [
        (100,1.1,1.2,"DIRECT",110),
        (-100,1.1,1.2,"DIRECT",-120),
        (15000,149,150,"INVERSE",100),
        (-14900,149,150,"INVERSE",-100),
        (0,149,150,"INVERSE",0),
        (0,1.1,1.2,"DIRECT",0)
    ]
)
def test_conversion(pnl,bid,ask,direction,expected):
    assert m.convert_pnl_to_usd(
        pnl,bid,ask,direction
    ) == pytest.approx(expected)


@pytest.mark.parametrize(
    "pnl,bid,ask,direction",
    [
        (100,0,1,"DIRECT"),
        (100,2,1,"DIRECT"),
        (100,-1,1,"DIRECT"),
        (float("nan"),1,2,"DIRECT"),
        (100,1,float("inf"),"DIRECT"),
        (100,1,2,"UNKNOWN"),
        (True,1,2,"DIRECT")
    ]
)
def test_invalid_conversion(pnl,bid,ask,direction):
    with pytest.raises(ValueError):
        m.convert_pnl_to_usd(
            pnl,bid,ask,direction
        )


@pytest.mark.parametrize(
    "target,quote,max_age",
    [
        (100,100,10),
        (100,101,10),
        (100,89,10),
        (100,99,0),
        (100.0,99,10)
    ]
)
def test_invalid_time(target,quote,max_age):
    with pytest.raises(ValueError):
        m.validate_quote_time(
            target,quote,max_age
        )


def test_valid_boundary():
    assert m.validate_quote_time(
        100,90,10
    ) == 10


def test_tampered_authority(tmp_path):
    p = tmp_path/"authority.json"
    p.write_text("{}")

    with pytest.raises(
        ValueError,match="AUTHORITY_HASH_MISMATCH"
    ):
        m.sealed_bytes(p,"0"*64)


def test_missing_quote():
    with pytest.raises(
        ValueError,match="FX_QUOTE_UNAVAILABLE"
    ):
        m.convert_candidate_scenario(
            {"rows":{}},100,50,
            assumed_ask_spread=0.01
        )


def test_no_promotion():
    result = m.convert_candidate_scenario(
        {
            "direction":"DIRECT",
            "rows":{
                100:{"bid":1.1,"quote_epoch":99}
            }
        },
        100,-100,
        assumed_ask_spread=0.1
    )

    assert result["pnl_usd"] == pytest.approx(-120)
    assert result["promotion_allowed"] is False
    assert result[
        "historical_conversion_certified"
    ] is False


authority_path = Path(
    os.environ["P11_FX_AUTHORITY"]
)

raw = authority_path.read_bytes()
digest = hashlib.sha256(raw).hexdigest()
links = json.loads(raw)["links"]


@pytest.mark.parametrize(
    "link",links,
    ids=[
        r["symbol"]+"_"+r["timeframe"]
        for r in links
    ]
)
def test_actual_authority_binding(link):
    result = m.load_fx_candidates(
        authority_path,digest,
        symbol=link["symbol"],
        timeframe=link["timeframe"],
        source_sha256=link["target_source_sha256"]
    )

    assert len(result["rows"]) == link["matched_rows"]
    assert result["promotion_allowed"] is False

    assert result["full_coverage_candidate"] == (
        link["matched_rows"] == link["target_rows"]
    )

    assert result["bid_only"] is True

    for t,q in result["rows"].items():
        assert q["quote_epoch"] < t


def test_wrong_dataset_identity():
    link = links[0]

    with pytest.raises(
        ValueError,
        match="FX_DATASET_IDENTITY_MISMATCH"
    ):
        m.load_fx_candidates(
            authority_path,digest,
            symbol=link["symbol"],
            timeframe=link["timeframe"],
            source_sha256="0"*64
        )
