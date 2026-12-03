import json, hashlib, os, re, stat
from pathlib import Path
from datetime import datetime, UTC

def lineage_hash(obj):
    raw=json.dumps(obj,sort_keys=True,ensure_ascii=False,separators=(",",":"),allow_nan=False)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()

def _hash_regular_file(path,label):
    p=Path(path)
    if p.is_symlink() or not p.is_file():
        raise ValueError(label+"_FILE_MISSING_OR_UNSAFE")
    if not stat.S_ISREG(p.stat().st_mode):
        raise ValueError(label+"_NOT_REGULAR_FILE")
    return hashlib.sha256(p.read_bytes()).hexdigest()

def create_dataset_lineage(dataset,connector_manifest,path="mind_trader/reports/P8.64_dataset_lineage.json"):
    if not isinstance(dataset,dict) or not isinstance(connector_manifest,dict):
        raise ValueError("INVALID_LINEAGE_INPUT")
    source_file=connector_manifest.get("file_path")
    db_path=connector_manifest.get("db_path")
    source_hash=dataset.get("source_hash")
    if not isinstance(source_hash,str) or not re.fullmatch(r"[0-9a-f]{64}",source_hash):
        raise ValueError("INVALID_DATASET_SOURCE_HASH")
    manifest_hash=connector_manifest.get("file_checksum")
    if manifest_hash!=source_hash:
        raise ValueError("MANIFEST_DATASET_HASH_MISMATCH")
    actual_source_hash=_hash_regular_file(source_file,"SOURCE")
    if actual_source_hash!=source_hash:
        raise ValueError("SOURCE_FILE_HASH_MISMATCH")
    db_hash=_hash_regular_file(db_path,"DATABASE")
    quality=connector_manifest.get("ingestion_result",{}).get("quality")
    if not isinstance(quality,dict) or quality.get("quality_passed") is not True:
        raise ValueError("INGESTION_QUALITY_NOT_PASSED")
    if quality.get("rows")!=dataset.get("rows"):
        raise ValueError("INGESTION_ROW_COUNT_MISMATCH")
    lineage={
        "lineage":"P8.64_DATASET_LINEAGE",
        "created_at":datetime.now(UTC).isoformat(),
        "dataset_id":dataset.get("dataset_id"),
        "symbol":dataset.get("symbol"),
        "timeframe":dataset.get("timeframe"),
        "source_file":str(Path(source_file).resolve()),
        "source_hash":source_hash,
        "db_path":str(Path(db_path).resolve()),
        "db_hash":db_hash,
        "catalog_status":dataset.get("status"),
        "quality":quality,
        "production":"BLOCKED",
        "edge_claim":"NONE"
    }
    lineage["lineage_hash"]=lineage_hash(lineage)
    target=Path(path)
    if target.is_symlink():
        raise ValueError("UNSAFE_LINEAGE_OUTPUT_PATH")
    target.parent.mkdir(parents=True,exist_ok=True)
    temporary=target.with_name(target.name+".tmp")
    temporary.write_text(json.dumps(lineage,ensure_ascii=False,indent=2,allow_nan=False),encoding="utf-8")
    os.replace(temporary,target)
    return lineage

def verify_lineage(lineage):
    if not isinstance(lineage,dict):
        return {"valid":False,"decision":"LINEAGE_INVALID_TYPE","production":"BLOCKED","edge_claim":"NONE"}
    h=lineage.get("lineage_hash")
    x=dict(lineage);x.pop("lineage_hash",None)
    try:
        valid=isinstance(h,str) and re.fullmatch(r"[0-9a-f]{64}",h) is not None and lineage_hash(x)==h
    except (TypeError,ValueError,OverflowError):
        valid=False
    return {
        "valid":valid,
        "dataset_id":lineage.get("dataset_id"),
        "decision":"LINEAGE_OK" if valid else "LINEAGE_TAMPERED",
        "production":"BLOCKED",
        "edge_claim":"NONE"
    }
