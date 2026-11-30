from pathlib import Path
import hashlib
import importlib.util
import json
import os
import pytest
import csv
import io
import math

repo=Path(__file__).resolve().parents[2]

from mind_trader.app.backtest import causal_financial_authority as fx

if not all(os.environ.get(k) for k in ("P11_MULTI","P11_BASE")):
    pytest.skip(
        "External sealed FX evidence not configured",
        allow_module_level=True
    )

multi=Path(os.environ["P11_MULTI"])
base=Path(os.environ["P11_BASE"])

authority_path=multi/"multi_resolution_fx_authority.json"

def sha(p):
    return hashlib.sha256(
        Path(p).read_bytes()
    ).hexdigest()

doc=json.loads(authority_path.read_bytes())

def load(link,path=authority_path,digest=None):
    return fx.load_fx_candidates(
        path,digest or sha(path),
        symbol=link["symbol"],
        timeframe=link["timeframe"],
        source_sha256=link["target_source_sha256"]
    )

@pytest.mark.parametrize(
    "link",doc["links"],
    ids=lambda r:r["symbol"]+"_"+r["timeframe"]
)
def test_actual_multiresolution_link(link):
    a=load(link)

    assert len(a["rows"])==link["matched_rows"]
    assert a["promotion_allowed"] is False

    for target,q in a["rows"].items():
        assert 0<target*1000-q["quote_epoch_ms"]<=(
            link["maximum_quote_age_seconds"]*1000
        )

        for pnl in (100.0,-100.0):
            r=fx.convert_candidate_scenario(
                a,target,pnl,assumed_ask_spread=0.001
            )

            ask=q["observed_ask"]

            if ask is None:
                ask=q["bid"]+0.001
                assert r["observed_ask"] is None
                assert r["assumed_ask"]==ask
            else:
                assert r["observed_ask"]==ask
                assert r["assumed_ask"] is None

            if a["direction"]=="DIRECT":
                expected=pnl*(q["bid"] if pnl>=0 else ask)
            else:
                expected=pnl/(ask if pnl>=0 else q["bid"])

            assert math.isclose(
                r["pnl_usd"],expected,rel_tol=1e-12
            )

            assert r["effective_ask"]==ask
            assert r["historical_conversion_certified"] is False

def test_v2_compatibility():
    path=base/"fx_quote_authority_candidate.json"
    old=json.loads(path.read_bytes())
    link=old["links"][0]
    a=load(link,path)

    target=next(iter(a["rows"]))

    r=fx.convert_candidate_scenario(
        a,target,100,assumed_ask_spread=0.001
    )

    assert r["cost_basis"]=="ASSUMED_ASK_RESEARCH_SCENARIO"

def test_missing_quote():
    a=load(doc["links"][0])

    with pytest.raises(ValueError,match="FX_QUOTE_UNAVAILABLE"):
        fx.convert_candidate_scenario(
            a,-1,100,assumed_ask_spread=0.001
        )

def test_wrong_authority_hash():
    with pytest.raises(ValueError,match="AUTHORITY_HASH_MISMATCH"):
        load(doc["links"][0],digest="0"*64)

@pytest.mark.parametrize(
    "fault",[
        "future","stale","same_instant",
        "unknown_basis","invalid_ask",
        "unfinished_m1","duplicate",
        "false_certification","wrong_age",
        "invalid_source_hash"
    ]
)
def test_reject_corrupted_quote(tmp_path,fault):
    d=json.loads(authority_path.read_bytes())
    link=d["links"][0]

    with open(
        link["rates_file"],encoding="utf-8-sig",newline=""
    ) as f:
        reader=csv.DictReader(f)
        fields=reader.fieldnames
        rows=list(reader)

    r=rows[0]
    target=int(r["target_epoch"])*1000

    if fault=="future":
        r["quote_epoch_ms"]=str(target+1)
    elif fault=="stale":
        r["quote_epoch_ms"]=str(
            target-link["maximum_quote_age_seconds"]*1000-1
        )
    elif fault=="same_instant":
        r["quote_epoch_ms"]=str(target)
    elif fault=="unknown_basis":
        r["quote_basis"]="UNKNOWN"
    elif fault=="invalid_ask":
        r["quote_basis"]="OBSERVED_BID_ASK_TICK"
        r["ask"]="0"
    elif fault=="unfinished_m1":
        r["quote_basis"]="M1_BID_OPEN"
        r["quote_epoch_ms"]=str(target-1000)
        r["age_milliseconds"]="1000"
    elif fault=="duplicate":
        rows.append(dict(r))
    elif fault=="false_certification":
        r["historical_conversion_certified"]="True"
    elif fault=="wrong_age":
        r["age_milliseconds"]="1"
    elif fault=="invalid_source_hash":
        r["source_sha256"]="INVALID"

    rates=tmp_path/"rates.csv"

    with rates.open(
        "w",encoding="utf-8",newline=""
    ) as f:
        writer=csv.DictWriter(f,fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)

    link["rates_file"]=str(rates)
    link["rates_sha256"]=sha(rates)

    path=tmp_path/"authority.json"
    path.write_text(json.dumps(d),encoding="utf-8")

    with pytest.raises(ValueError):
        load(link,path)

def test_observed_tick_ignores_assumed_spread():
    count=0

    for link in doc["links"]:
        a=load(link)

        for target,q in a["rows"].items():
            if q.get("observed_ask") is None:
                continue

            first=fx.convert_candidate_scenario(
                a,target,100,assumed_ask_spread=0
            )

            second=fx.convert_candidate_scenario(
                a,target,100,assumed_ask_spread=999
            )

            assert first==second
            count+=1

    assert count==3
