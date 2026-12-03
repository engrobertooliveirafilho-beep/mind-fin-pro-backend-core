import hashlib, json, re
from pathlib import Path
from mind_trader.app.data.data_catalog import require_dataset_approved, dataset_id
from mind_trader.app.data.dataset_lineage import verify_lineage

def _hash_file(path):
    p=Path(path)
    if p.is_symlink() or not p.is_file():
        return None
    return hashlib.sha256(p.read_bytes()).hexdigest()

def require_dataset_with_lineage(dataset_id_value,catalog_path="mind_trader/reports/P8.61_data_catalog.json",lineage_path="mind_trader/reports/P8.64_dataset_lineage.json"):
    ds=require_dataset_approved(dataset_id_value,catalog_path)
    if not ds["allowed"]:
        return {"allowed":False,"decision":ds["decision"],"dataset_check":ds,"production":"BLOCKED","edge_claim":"NONE"}

    p=Path(lineage_path)
    if p.is_symlink() or not p.is_file():
        return {"allowed":False,"decision":"BLOCK_LINEAGE_NOT_FOUND","dataset_check":ds,"production":"BLOCKED","edge_claim":"NONE"}
    try:
        lineage=json.loads(p.read_text(encoding="utf-8"),parse_constant=lambda value: (_ for _ in ()).throw(ValueError("NONFINITE_JSON")))
    except (OSError,ValueError,json.JSONDecodeError):
        return {"allowed":False,"decision":"BLOCK_LINEAGE_INVALID_JSON","dataset_check":ds,"production":"BLOCKED","edge_claim":"NONE"}
    if lineage.get("dataset_id")!=dataset_id_value:
        return {"allowed":False,"decision":"BLOCK_LINEAGE_DATASET_MISMATCH","dataset_check":ds,"lineage_dataset_id":lineage.get("dataset_id"),"production":"BLOCKED","edge_claim":"NONE"}

    v=verify_lineage(lineage)
    if not v["valid"]:
        return {"allowed":False,"decision":"BLOCK_LINEAGE_INVALID","lineage_check":v,"production":"BLOCKED","edge_claim":"NONE"}

    dataset=ds.get("dataset",{})
    if lineage.get("symbol")!=dataset.get("symbol") or lineage.get("timeframe")!=dataset.get("timeframe"):
        return {"allowed":False,"decision":"BLOCK_LINEAGE_IDENTITY_MISMATCH","dataset_check":ds,"production":"BLOCKED","edge_claim":"NONE"}
    if lineage.get("catalog_status")!=dataset.get("status") or dataset.get("quality_passed") is not True:
        return {"allowed":False,"decision":"BLOCK_CATALOG_QUALITY_MISMATCH","dataset_check":ds,"production":"BLOCKED","edge_claim":"NONE"}
    source_hash=dataset.get("source_hash")
    if not isinstance(source_hash,str) or not re.fullmatch(r"[0-9a-f]{64}",source_hash):
        return {"allowed":False,"decision":"BLOCK_SOURCE_HASH_INVALID","dataset_check":ds,"production":"BLOCKED","edge_claim":"NONE"}
    if lineage.get("source_hash")!=source_hash or dataset_id(dataset.get("symbol"),dataset.get("timeframe"),source_hash)!=dataset_id_value:
        return {"allowed":False,"decision":"BLOCK_SOURCE_HASH_MISMATCH","dataset_check":ds,"production":"BLOCKED","edge_claim":"NONE"}
    actual_source_hash=_hash_file(lineage.get("source_file",""))
    if actual_source_hash!=source_hash:
        return {"allowed":False,"decision":"BLOCK_SOURCE_FILE_HASH_MISMATCH","dataset_check":ds,"production":"BLOCKED","edge_claim":"NONE"}
    db_hash=lineage.get("db_hash")
    if not isinstance(db_hash,str) or not re.fullmatch(r"[0-9a-f]{64}",db_hash):
        return {"allowed":False,"decision":"BLOCK_DATABASE_HASH_INVALID","dataset_check":ds,"production":"BLOCKED","edge_claim":"NONE"}
    actual_db_hash=_hash_file(lineage.get("db_path",""))
    if actual_db_hash!=db_hash:
        return {"allowed":False,"decision":"BLOCK_DATABASE_HASH_MISMATCH","dataset_check":ds,"production":"BLOCKED","edge_claim":"NONE"}
    quality=lineage.get("quality")
    if not isinstance(quality,dict) or quality.get("quality_passed") is not True or quality.get("rows")!=dataset.get("rows"):
        return {"allowed":False,"decision":"BLOCK_LINEAGE_QUALITY_MISMATCH","dataset_check":ds,"production":"BLOCKED","edge_claim":"NONE"}

    return {"allowed":True,"decision":"DATASET_AND_LINEAGE_OK","dataset_check":ds,"lineage_check":v,"source_hash_verified":True,"database_hash_verified":True,"production":"BLOCKED","edge_claim":"NONE"}
