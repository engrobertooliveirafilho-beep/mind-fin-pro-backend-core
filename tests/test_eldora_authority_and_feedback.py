import csv,json,hashlib
from datetime import datetime,timedelta
from pathlib import Path
import pytest
from app.runtime.p2397_paper_feedback_consumer import consume_feedback
from app.runtime.p2397_paper_feedback_pipeline import process_p2380_feedback
from app.runtime.p2397_meta_learning_offline import build_meta_learning
from app.runtime.p2380_de40_forward_paper_feedback_loop_and_pnl_tracking import run

def valid(**changes):
    x={"symbol":"EURUSD","timeframe":"H1","strategy_id":"TREND","regime":"TRENDING","dataset_sha256":"a"*64,"window_id":"OOS-2026-01","sample_count":40,"profit_factor":1.6,"expectancy_r":0.2,"max_drawdown_r":2.0,"out_of_sample":True,"independent_validation":True}; x.update(changes); return x

def write_csv(path,rows):
    with path.open("w",newline="",encoding="utf-8") as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)

def make_run(root,symbol,start,price):
    data=root/"data"; data.mkdir(parents=True); candles=[]
    for i in range(900):
        t=(start+timedelta(hours=i)).isoformat(); p=price+i*.02
        candles.append({"time":t,"open":p,"high":p+2,"low":p-2,"close":p+.5,"tick_volume":10})
    write_csv(data/f"MT5_{symbol}_H1_raw.csv",candles)
    signals=[{"symbol":symbol,"timeframe":"H1","time":candles[15+i*25]["time"],"direction":"BUY","family":"TREND","regime":"TRENDING"} for i in range(30)]
    bus=root/"signals.csv"; write_csv(bus,signals)
    return run(bus,data,root/"out")["outputs"]["feedback_all"]

def test_order_payload_rejected():
    with pytest.raises(ValueError,match="FEEDBACK_SCHEMA_REJECTED"): consume_feedback(valid(order={"side":"BUY"}))
def test_position_payload_rejected():
    with pytest.raises(ValueError,match="FEEDBACK_SCHEMA_REJECTED"): consume_feedback(valid(position={"qty":1}))
def test_risk_payload_rejected():
    with pytest.raises(ValueError,match="FEEDBACK_SCHEMA_REJECTED"): consume_feedback(valid(risk_policy={"max_daily_loss":100}))
def test_promoted_stats_stay_research_only():
    d=build_meta_learning({"decision":"PROMOTE_SCORE"},[{"id":"h1"}]).evaluate()
    assert d.decision=="RESEARCH_ONLY" and d.allowed_for_runtime is False

def test_p2380_to_p2397_oos_pipeline_has_no_authority(tmp_path):
    train=make_run(tmp_path/"train","EURUSD",datetime(2024,1,1),100)
    val=make_run(tmp_path/"val","EURUSD",datetime(2025,1,1),150)
    rows=list(csv.DictReader(Path(val).open(encoding="utf-8"))); digest=rows[0]["dataset_sha256"]
    manifest=tmp_path/"validation.json"
    manifest.write_text(json.dumps({"out_of_sample":True,"independent_validation":True,"validator_id":"P2383C","validation_run_id":"WF-EURUSD-2025","window_id":"OOS-2025-EURUSD-H1","training_feedback_sha256":hashlib.sha256(Path(train).read_bytes()).hexdigest(),"validation_feedback_sha256":hashlib.sha256(Path(val).read_bytes()).hexdigest(),"dataset_sha256_by_instrument_timeframe":{"EURUSD|H1":digest}}))
    result=process_p2380_feedback(train,val,manifest,[{"id":"hypothesis"}])
    assert result["feedback_count"]==1 and result["instruments"]==["EURUSD"]
    assert result["decision"]=="RESEARCH_ONLY"
    assert result["runtime_authority"] is False and result["may_change_orders"] is False
    assert result["may_change_positions"] is False and result["may_change_risk"] is False
    assert result["learning_allowed_for_runtime"] is False and result["learning_risk_changes_allowed"] is False
    assert result["learning_memory"][0]["symbol"]=="EURUSD"

def test_reused_training_dataset_is_rejected(tmp_path):
    train=make_run(tmp_path/"train","EURUSD",datetime(2024,1,1),100); val=make_run(tmp_path/"val","EURUSD",datetime(2025,1,1),150)
    tr=list(csv.DictReader(Path(train).open(encoding="utf-8"))); vr=list(csv.DictReader(Path(val).open(encoding="utf-8")))
    for row in vr: row["dataset_sha256"]=tr[0]["dataset_sha256"]; row["family"]="OTHER_CONTEXT"
    write_csv(Path(val),vr)
    manifest=tmp_path/"validation.json"
    manifest.write_text(json.dumps({"out_of_sample":True,"independent_validation":True,"validator_id":"P2383C","validation_run_id":"WF-EURUSD-2025","window_id":"OOS","training_feedback_sha256":hashlib.sha256(Path(train).read_bytes()).hexdigest(),"validation_feedback_sha256":hashlib.sha256(Path(val).read_bytes()).hexdigest(),"dataset_sha256_by_instrument_timeframe":{"EURUSD|H1":tr[0]["dataset_sha256"]}}))
    with pytest.raises(ValueError,match="TRAIN_VALIDATION_DATASET_REUSED"): process_p2380_feedback(train,val,manifest,[])
