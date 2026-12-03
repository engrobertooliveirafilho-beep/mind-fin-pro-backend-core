import csv, math, hashlib
from pathlib import Path
from mind_trader.app.backtest.market_core import ingest_ohlcv_csv
from mind_trader.app.orchestration.research_orchestrator import run_research_orchestrator
from mind_trader.app.backtest import massive_cluster
from mind_trader.app.data.data_catalog import register_dataset
from mind_trader.app.data.dataset_lineage import create_dataset_lineage

def seed(tmp_path):
    p=tmp_path/"ohlcv.csv";dbp=tmp_path/"m.sqlite"
    with open(p,"w",encoding="utf-8",newline="") as f:
        w=csv.writer(f);w.writerow(["ts","open","high","low","close","volume"]);price=100
        for i in range(180):
            price+=math.sin(i/8)*0.3+0.05
            w.writerow([f"2026-01-01T{i//60+9:02d}:{i%60:02d}:00",price-0.1,price+0.3,price-0.3,price,1000+i])
    ingest_ohlcv_csv(p,"TEST","1m",str(dbp))
    source_hash=hashlib.sha256(p.read_bytes()).hexdigest()
    catalog=tmp_path/"catalog.json";lineage=tmp_path/"lineage.json"
    ds=register_dataset("TEST","1m",source_hash,180,True,str(catalog))
    create_dataset_lineage(ds,{"file_path":str(p),"file_checksum":source_hash,"db_path":str(dbp),"ingestion_result":{"quality":{"rows":180,"quality_passed":True}}},str(lineage))
    return dbp,catalog,lineage,ds

def run_with_seed(tmp_path,limit=5):
    dbp,catalog,lineage,ds=seed(tmp_path)
    report=run_research_orchestrator(symbols=("TEST",),timeframes=("1m",),db_path=str(dbp),limit=limit,dataset_ids={"TEST|1m":ds["dataset_id"]},catalog_path=str(catalog),lineage_path=str(lineage))
    return report,ds

def test_orchestrator_runs_full_pipeline(tmp_path):
    r,ds=run_with_seed(tmp_path,5)
    assert r["decision"] in ["RESEARCH_ORCHESTRATION_COMPLETE","RESEARCH_ORCHESTRATION_COMPLETED_WITH_BLOCKS","RESEARCH_ORCHESTRATION_BLOCKED"]
    assert r["decision"] != "RESEARCH_ORCHESTRATION_COMPLETE" or r["cluster"]["blocked"] == 0
    assert r["production"]=="BLOCKED"
    assert r["live"]=="FORBIDDEN"
    assert r["edge_claim"]=="NONE"
    assert r["genomes_executed"]==5
    assert r["dataset_ids"]=={"TEST|1m":ds["dataset_id"]}
    assert "run_id" in r and "snapshot_hash" in r and "ledger_hash" in r

def test_orchestrator_writes_report(tmp_path):
    run_with_seed(tmp_path,3)
    assert Path("mind_trader/reports/P8.44_research_orchestrator_report.json").exists()

def test_orchestrator_committee_blocks_incomplete_evidence(tmp_path):
    r,_=run_with_seed(tmp_path,3)
    assert r["committee"]["result"]["decision"] in ["REJECTED_EDGE","INCOMPLETE_EVIDENCE"]
    assert r["committee"]["production"]=="BLOCKED"

def test_metrics_only_backtest_is_not_reconstructed_as_trades():
    report={"metrics":{"trades":12,"expectancy":75.0,"profit_factor":1.8}}
    assert massive_cluster.extract_real_trades(report)==[]

def test_genome_backtest_blocks_when_only_aggregate_metrics_exist(monkeypatch):
    monkeypatch.setattr(massive_cluster,"require_dataset_with_lineage",lambda *a,**k:{"allowed":True,"dataset_check":{"dataset":{"symbol":"TEST","timeframe":"1m"}}})
    monkeypatch.setattr(massive_cluster,"validate_genome",lambda genome:(True,"OK"))
    monkeypatch.setattr(massive_cluster,"backtest_sma_cross",lambda *args,**kwargs:{"metrics":{"trades":12,"expectancy":75.0,"profit_factor":1.8}})
    genome={"genome_id":"test-genome","strategy_type":"SMA_CROSS","symbol":"TEST","timeframe":"1m","params":{"fast":9,"slow":21}}
    result=massive_cluster.run_genome_backtest(genome,"unused.sqlite",dataset_id="ds1")
    assert result["status"]=="BLOCKED_NO_ACTUAL_TRADES"
    assert "validation" not in result
    assert "NO_CLOSED_TRADE_ROWS" in result["reason"]

def test_orchestrator_blocks_missing_dataset_map(tmp_path):
    dbp,catalog,lineage,ds=seed(tmp_path)
    r=run_research_orchestrator(symbols=("TEST",),timeframes=("1m",),db_path=str(dbp),limit=2,catalog_path=str(catalog),lineage_path=str(lineage))
    assert r["genomes_executed"]==2
    assert r["decision"]=="RESEARCH_ORCHESTRATION_BLOCKED"
    assert r["cluster"]["blocked"]==2
    assert all(x["status"]=="BLOCKED_DATASET_LINEAGE_REQUIRED" for x in r["cluster"]["ranking"])
