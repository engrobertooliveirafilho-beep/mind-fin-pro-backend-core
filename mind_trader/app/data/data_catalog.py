import json, hashlib, re
from pathlib import Path
from datetime import datetime, UTC

def dataset_id(symbol,timeframe,source_hash):
    raw=f"{symbol}|{timeframe}|{source_hash}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]

def register_dataset(symbol,timeframe,source_hash,rows,quality_passed,path="mind_trader/reports/P8.61_data_catalog.json"):
    if not isinstance(symbol,str) or not symbol or symbol != symbol.strip():
        raise ValueError("INVALID_DATASET_SYMBOL")
    if not isinstance(timeframe,str) or not timeframe or timeframe != timeframe.strip():
        raise ValueError("INVALID_DATASET_TIMEFRAME")
    if not isinstance(source_hash,str) or not re.fullmatch(r"[0-9a-f]{64}",source_hash):
        raise ValueError("INVALID_SOURCE_SHA256")
    if type(rows) is not int or rows <= 0:
        raise ValueError("INVALID_DATASET_ROW_COUNT")
    if type(quality_passed) is not bool:
        raise ValueError("INVALID_QUALITY_FLAG")
    ds={
        "dataset_id":dataset_id(symbol,timeframe,source_hash),
        "symbol":symbol,
        "timeframe":timeframe,
        "source_hash":source_hash,
        "rows":rows,
        "quality_passed":quality_passed,
        "registered_at":datetime.now(UTC).isoformat(),
        "status":"APPROVED_FOR_RESEARCH" if quality_passed and rows>=90 else "BLOCKED_DATASET",
        "production":"BLOCKED",
        "edge_claim":"NONE"
    }
    p=Path(path)
    if p.is_symlink():
        raise ValueError("UNSAFE_CATALOG_PATH")
    p.parent.mkdir(parents=True,exist_ok=True)
    catalog=[]
    if p.exists():
        catalog=json.loads(p.read_text(encoding="utf-8"))
        if not isinstance(catalog,list):
            raise ValueError("INVALID_CATALOG_FORMAT")
    catalog=[x for x in catalog if x.get("dataset_id")!=ds["dataset_id"]]+[ds]
    temporary=p.with_name(p.name+".tmp")
    temporary.write_text(json.dumps(catalog,ensure_ascii=False,indent=2,allow_nan=False),encoding="utf-8")
    temporary.replace(p)
    return ds

def load_catalog(path="mind_trader/reports/P8.61_data_catalog.json"):
    p=Path(path)
    if not p.exists(): return []
    data=json.loads(p.read_text(encoding="utf-8"))
    if not isinstance(data,list): raise ValueError("INVALID_CATALOG_FORMAT")
    return data

def require_dataset_approved(dataset_id_value,path="mind_trader/reports/P8.61_data_catalog.json"):
    for ds in load_catalog(path):
        if ds.get("dataset_id")==dataset_id_value:
            allowed=ds.get("status")=="APPROVED_FOR_RESEARCH" and ds.get("quality_passed") is True
            return {"allowed":allowed,"dataset":ds,"decision":"DATASET_OK" if allowed else "BLOCK_DATASET_NOT_APPROVED","production":"BLOCKED"}
    return {"allowed":False,"decision":"BLOCK_DATASET_NOT_FOUND","production":"BLOCKED"}
