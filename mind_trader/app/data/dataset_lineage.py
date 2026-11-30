import json, hashlib
from pathlib import Path
from datetime import datetime, UTC

def lineage_hash(obj):
    raw=json.dumps(obj,sort_keys=True,ensure_ascii=False,separators=(",",":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()

def create_dataset_lineage(dataset, connector_manifest, path="mind_trader/reports/P8.64_dataset_lineage.json"):
    lineage={
        "lineage":"P8.64_DATASET_LINEAGE",
        "created_at":datetime.now(UTC).isoformat(),
        "dataset_id":dataset.get("dataset_id"),
        "symbol":dataset.get("symbol"),
        "timeframe":dataset.get("timeframe"),
        "source_file":connector_manifest.get("file_path"),
        "source_hash":connector_manifest.get("file_checksum"),
        "db_path":connector_manifest.get("db_path"),
        "catalog_status":dataset.get("status"),
        "quality":connector_manifest.get("ingestion_result",{}).get("quality"),
        "production":"BLOCKED",
        "edge_claim":"NONE"
    }
    lineage["lineage_hash"]=lineage_hash(lineage)
    Path(path).parent.mkdir(parents=True,exist_ok=True)
    Path(path).write_text(json.dumps(lineage,ensure_ascii=False,indent=2),encoding="utf-8")
    return lineage

def verify_lineage(lineage):
    result = {
        "valid": False,
        "dataset_id": None,
        "decision": "LINEAGE_INVALID",
        "source_integrity_verified": False,
        "provenance_certified": False,
        "production": "BLOCKED",
        "edge_claim": "NONE"
    }

    if not isinstance(lineage, dict):
        return result

    result["dataset_id"] = lineage.get("dataset_id")

    h = lineage.get("lineage_hash")
    x = dict(lineage)
    x.pop("lineage_hash", None)

    try:
        if lineage_hash(x) != h:
            result["decision"] = "LINEAGE_TAMPERED"
            return result

        if not all(
            isinstance(lineage.get(k), str)
            and lineage[k].strip()
            for k in ("dataset_id", "symbol", "timeframe")
        ):
            result["decision"] = "LINEAGE_IDENTITY_INVALID"
            return result

        digest = lineage.get("source_hash")
        source = lineage.get("source_file")

        if (
            not isinstance(digest, str)
            or len(digest) != 64
            or any(c not in "0123456789abcdefABCDEF" for c in digest)
        ):
            result["decision"] = "LINEAGE_SOURCE_HASH_INVALID"
            return result

        if not isinstance(source, str) or not source.strip():
            result["decision"] = "LINEAGE_SOURCE_MISSING"
            return result

        p = Path(source)

        if not p.is_file():
            result["decision"] = "LINEAGE_SOURCE_MISSING"
            return result

        sha = hashlib.sha256()

        with p.open("rb") as f:
            for chunk in iter(lambda: f.read(1048576), b""):
                sha.update(chunk)

        if sha.hexdigest() != digest.lower():
            result["decision"] = "LINEAGE_SOURCE_TAMPERED"
            return result

        result.update({
            "valid": True,
            "decision": "LINEAGE_OK",
            "source_integrity_verified": True
        })

        return result

    except (OSError, ValueError, TypeError):
        result["decision"] = "LINEAGE_VERIFICATION_ERROR"
        return result
