import csv, math, hashlib
from pathlib import Path
from mind_trader.app.backtest.market_core import ingest_ohlcv_csv
from mind_trader.app.genomes.strategy_genome import generate_strategy_genomes, make_genome
from mind_trader.app.backtest.massive_cluster import run_genome_backtest, massive_backtest_cluster, save_cluster_report
from mind_trader.app.data.data_catalog import register_dataset
from mind_trader.app.data.dataset_lineage import create_dataset_lineage

def seed(tmp_path):
    p=tmp_path/"ohlcv.csv"; dbp=tmp_path/"m.sqlite"; price=100
    with open(p,"w",encoding="utf-8",newline="") as f:
        w=csv.writer(f);w.writerow(["ts","open","high","low","close","volume"])
        for i in range(180):
            price+=math.sin(i/8)*0.3+0.05
            w.writerow([f"2026-01-01T{i//60+9:02d}:{i%60:02d}:00",price-0.1,price+0.3,price-0.3,price,1000+i])
    ingest_ohlcv_csv(p,"TEST","1m",str(dbp))
    source_hash=hashlib.sha256(p.read_bytes()).hexdigest()
    catalog=tmp_path/"catalog.json";lineage=tmp_path/"lineage.json"
    ds=register_dataset("TEST","1m",source_hash,180,True,str(catalog))
    create_dataset_lineage(ds,{"file_path":str(p),"file_checksum":source_hash,"db_path":str(dbp),"ingestion_result":{"quality":{"rows":180,"quality_passed":True}}},str(lineage))
    return dbp,catalog,lineage,ds

def test_run_valid_sma_genome(tmp_path):
    dbp,catalog,lineage,ds=seed(tmp_path)
    g=make_genome("SMA_CROSS","TEST","1m","TREND_UP",{"fast":5,"slow":21})
    r=run_genome_backtest(g,str(dbp),dataset_id=ds["dataset_id"],catalog_path=str(catalog),lineage_path=str(lineage))
    assert r["status"] in ["TESTED","FAILED","BLOCKED_NO_ACTUAL_TRADES"]
    assert r["production"]=="BLOCKED"
    assert r["edge_claim"]=="NONE"

def test_blocks_invalid_genome(tmp_path):
    dbp,catalog,lineage,ds=seed(tmp_path)
    g=make_genome("SMA_CROSS","TEST","1m","UNDEFINED",{"fast":5,"slow":21})
    r=run_genome_backtest(g,str(dbp),dataset_id=ds["dataset_id"],catalog_path=str(catalog),lineage_path=str(lineage))
    assert r["status"]=="BLOCKED"

def test_cluster_runs_and_stays_research_only(tmp_path):
    dbp,catalog,lineage,ds=seed(tmp_path)
    gs=generate_strategy_genomes(symbols=("TEST",),timeframes=("1m",))
    r=massive_backtest_cluster(gs,str(dbp),limit=10,dataset_ids={"TEST|1m":ds["dataset_id"]},catalog_path=str(catalog),lineage_path=str(lineage))
    assert r["executed"]==10
    assert r["decision"]=="RESEARCH_ONLY"
    assert r["production"]=="BLOCKED"
    assert r["edge_claim"]=="NONE"

def test_breakout_strategy_now_supported(tmp_path):
    dbp,catalog,lineage,ds=seed(tmp_path)
    g=make_genome("BREAKOUT","TEST","1m","EXPANSION_HIGH_VOL",{"lookback":20,"buffer":0.0})
    r=run_genome_backtest(g,str(dbp),dataset_id=ds["dataset_id"],catalog_path=str(catalog),lineage_path=str(lineage))
    assert r["status"] in ["TESTED","BLOCKED_NO_ACTUAL_TRADES"]

def test_blocks_without_dataset_id(tmp_path):
    dbp,catalog,lineage,ds=seed(tmp_path)
    g=make_genome("SMA_CROSS","TEST","1m","TREND_UP",{"fast":5,"slow":21})
    r=run_genome_backtest(g,str(dbp),catalog_path=str(catalog),lineage_path=str(lineage))
    assert r["status"]=="BLOCKED_DATASET_LINEAGE_REQUIRED"

def test_save_cluster_report(tmp_path):
    out=save_cluster_report({"ok":True},str(tmp_path/"cluster.json"))
    assert Path(out).exists()
