import csv, math
from pathlib import Path
from mind_trader.app.backtest.market_core import ingest_ohlcv_csv
from mind_trader.app.genomes.strategy_genome import make_genome, generate_strategy_genomes
from mind_trader.app.backtest.massive_cluster import run_genome_backtest, massive_backtest_cluster, backtest_breakout, backtest_pullback

def seed(tmp_path):
    p=tmp_path/"ohlcv.csv"; dbp=tmp_path/"m.sqlite"; price=100
    with open(p,"w",encoding="utf-8",newline="") as f:
        w=csv.writer(f); w.writerow(["ts","open","high","low","close","volume"])
        for i in range(220):
            price += math.sin(i/8)*0.3 + 0.05
            w.writerow([f"2026-01-01T{i//60+9:02d}:{i%60:02d}:00",price-0.1,price+0.3,price-0.3,price,1000+i])
    ingest_ohlcv_csv(p,"TEST","1m",str(dbp)); return dbp

def test_breakout_real_engine_runs(tmp_path):
    dbp=seed(tmp_path)
    r=backtest_breakout("TEST","1m",db_path=str(dbp))
    assert r["strategy"]=="BREAKOUT"
    assert r["production"]=="BLOCKED"

def test_pullback_real_engine_runs(tmp_path):
    dbp=seed(tmp_path)
    r=backtest_pullback("TEST","1m",db_path=str(dbp))
    assert r["strategy"]=="PULLBACK"
    assert r["edge_claim"]=="NONE"

def test_breakout_genome_is_tested_not_skipped(tmp_path):
    dbp=seed(tmp_path)
    authority=_seal_research_fixture(tmp_path,dbp)
    g=make_genome("BREAKOUT","TEST","1m","EXPANSION_HIGH_VOL",{"lookback":20,"buffer":0.0})
    r=run_genome_backtest(g,str(dbp),**authority)
    assert r["status"]=="TESTED"

def test_pullback_genome_is_tested_not_skipped(tmp_path):
    dbp=seed(tmp_path)
    authority=_seal_research_fixture(tmp_path,dbp)
    g=make_genome("PULLBACK","TEST","1m","TREND_UP",{"ema":20,"pullback_depth":0.5})
    r=run_genome_backtest(g,str(dbp),**authority)
    assert r["status"]=="TESTED"

def test_cluster_tests_multiple_strategy_families(tmp_path):
    dbp=seed(tmp_path)
    authority=_seal_research_fixture(tmp_path,dbp)
    gs=generate_strategy_genomes(symbols=("TEST",),timeframes=("1m",))
    r=massive_backtest_cluster(gs,str(dbp),limit=999,**authority)
    tested={x.get("backtest",{}).get("strategy") for x in r["ranking"] if x["status"]=="TESTED"}
    assert "SMA_CROSS" in tested
    assert "BREAKOUT" in tested
    assert "PULLBACK" in tested
    assert r["production"]=="BLOCKED"




def _seal_research_fixture(tmp_path, dbp):
    import hashlib
    from mind_trader.app.data.data_catalog import register_dataset
    from mind_trader.app.data.dataset_lineage import create_dataset_lineage
    from mind_trader.app.data.dataset_lineage_gate import require_dataset_with_lineage

    sources=list(tmp_path.glob("*.csv"))

    if len(sources)!=1:
        raise RuntimeError("AMBIGUOUS_FIXTURE_SOURCE")

    source=sources[0]
    digest=hashlib.sha256(source.read_bytes()).hexdigest()

    from mind_trader.app.backtest.market_core import read_canonical_ohlcv

    rows=len(read_canonical_ohlcv(source))
    catalog=tmp_path/"p845_catalog.json"
    lineage=tmp_path/"p845_lineage.json"

    ds=register_dataset(
        "TEST","1m",digest,rows,True,str(catalog)
    )

    create_dataset_lineage(
        ds,{
            "file_path":str(source),
            "file_checksum":digest,
            "db_path":str(dbp)
        },str(lineage)
    )

    gate=require_dataset_with_lineage(
        ds["dataset_id"],str(catalog),str(lineage),
        expected_symbol="TEST",
        expected_timeframe="1m",
        expected_db_path=str(dbp)
    )

    assert gate["allowed"],gate

    return {
        "dataset_id":ds["dataset_id"],
        "catalog_path":str(catalog),
        "lineage_path":str(lineage)
    }
