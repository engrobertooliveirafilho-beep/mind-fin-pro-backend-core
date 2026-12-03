import hashlib
from pathlib import Path
import pytest
from mind_trader.app.data.data_catalog import dataset_id
from mind_trader.app.data.dataset_lineage import create_dataset_lineage, verify_lineage

def sample_inputs(tmp_path):
    source=tmp_path/"raw.csv"
    source.write_text("ts,open,high,low,close,volume\\n2026-01-01T09:00:00,1,2,0.5,1.5,100\\n",encoding="utf-8")
    db=tmp_path/"market.sqlite"
    db.write_bytes(b"test-db-snapshot")
    source_hash=hashlib.sha256(source.read_bytes()).hexdigest()
    dataset={"dataset_id":dataset_id("WIN","1m",source_hash),"symbol":"WIN","timeframe":"1m","source_hash":source_hash,"rows":100,"status":"APPROVED_FOR_RESEARCH"}
    manifest={"file_path":str(source),"file_checksum":source_hash,"db_path":str(db),"ingestion_result":{"quality":{"rows":100,"quality_passed":True}}}
    return dataset,manifest,source,db

def test_create_lineage(tmp_path):
    dataset,manifest,_,_=sample_inputs(tmp_path)
    r=create_dataset_lineage(dataset,manifest,str(tmp_path/"lineage.json"))
    assert r["lineage"]=="P8.64_DATASET_LINEAGE"
    assert len(r["lineage_hash"])==64
    assert len(r["db_hash"])==64
    assert r["production"]=="BLOCKED"

def test_verify_lineage_ok(tmp_path):
    dataset,manifest,_,_=sample_inputs(tmp_path)
    r=create_dataset_lineage(dataset,manifest,str(tmp_path/"lineage.json"))
    v=verify_lineage(r)
    assert v["valid"] is True
    assert v["decision"]=="LINEAGE_OK"

def test_verify_lineage_tamper(tmp_path):
    dataset,manifest,_,_=sample_inputs(tmp_path)
    r=create_dataset_lineage(dataset,manifest,str(tmp_path/"lineage.json"))
    r["symbol"]="WDO"
    v=verify_lineage(r)
    assert v["valid"] is False
    assert v["decision"]=="LINEAGE_TAMPERED"

def test_create_lineage_rejects_source_hash_mismatch(tmp_path):
    dataset,manifest,_,_=sample_inputs(tmp_path)
    manifest["file_checksum"]="0"*64
    with pytest.raises(ValueError,match="MANIFEST_DATASET_HASH_MISMATCH"):
        create_dataset_lineage(dataset,manifest,str(tmp_path/"lineage.json"))

def test_create_lineage_rejects_missing_database(tmp_path):
    dataset,manifest,_,db=sample_inputs(tmp_path)
    db.unlink()
    with pytest.raises(ValueError,match="DATABASE_FILE_MISSING_OR_UNSAFE"):
        create_dataset_lineage(dataset,manifest,str(tmp_path/"lineage.json"))
