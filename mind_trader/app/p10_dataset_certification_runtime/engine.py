import json, hashlib
from pathlib import Path
from datetime import datetime, UTC

REQUIRED_CHECKS=[
    "schema_ok",
    "min_rows",
    "timestamp_order",
    "duplicate_ratio",
    "missing_ratio",
    "ohlcv_consistency",
    "price_variance",
    "volume_validity"
]

def certify_dataset(audit):
    import math

    if not isinstance(audit, dict):
        audit = {}

    def integer_at_least(value, minimum):
        return type(value) is int and value >= minimum

    def valid_ratio(value):
        return (
            type(value) in (int, float)
            and math.isfinite(value)
            and 0 <= value <= 0.001
        )

    checks = {
        "schema_ok": audit.get("schema_ok") is True,
        "min_rows": integer_at_least(audit.get("rows"), 200),
        "timestamp_order": audit.get("timestamp_order") is True,
        "duplicate_ratio": valid_ratio(audit.get("duplicate_ratio")),
        "missing_ratio": valid_ratio(audit.get("missing_ratio")),
        "ohlcv_consistency": audit.get("ohlcv_consistency") is True,
        "price_variance": integer_at_least(audit.get("unique_closes"), 20),
        "volume_validity": audit.get("volume_validity") is True
    }
    score=sum(checks.values())/len(checks)
    return {
        "checks":checks,
        "certification_score":round(score,6),
        "certified":False,
        "quality_checks_passed":score==1.0,
        "provenance_certified":False,
        "status":"QUALITY_PASS_PROVENANCE_PENDING" if score==1.0 else "REJECTED_OR_PENDING_FIX",
        "live":"FORBIDDEN",
        "real_broker":"DISABLED",
        "edge":"NOT_PROVEN",
        "causality":"NOT_PROVEN",
        "certified_at":datetime.now(UTC).isoformat()
    }

def register_certification(dataset_id,audit):
    cert=certify_dataset(audit)
    return {
        "dataset_id":dataset_id,
        "certification":cert,
        "lineage_hash":hashlib.sha256(json.dumps(audit,sort_keys=True).encode()).hexdigest(),
        "promotion_allowed":False
    }

def run():
    out=Path("reports/P10.2_DATASET_CERTIFICATION_RUNTIME")
    out.mkdir(parents=True,exist_ok=True)
    sample=register_certification("sample_dataset",{
        "schema_ok":True,
        "rows":220,
        "timestamp_order":True,
        "duplicate_ratio":0,
        "missing_ratio":0,
        "ohlcv_consistency":True,
        "unique_closes":50,
        "volume_validity":True
    })
    manifest={
        "STATUS":"P10.2_DATASET_CERTIFICATION_RUNTIME_IMPLEMENTED",
        "REQUIRED_CHECKS":REQUIRED_CHECKS,
        "SAMPLE_CERTIFIED":sample["certification"]["certified"],
        "LIVE":"FORBIDDEN",
        "REAL_BROKER":"DISABLED",
        "EDGE":"NOT_PROVEN",
        "CAUSALITY":"NOT_PROVEN",
        "EXPORT_READY":True
    }
    (out/"P10.2_sample_certification.json").write_text(json.dumps(sample,indent=2,ensure_ascii=False),encoding="utf-8")
    (out/"P10.2_manifest.json").write_text(json.dumps(manifest,indent=2,ensure_ascii=False),encoding="utf-8")
    return manifest

if __name__=="__main__":
    print(json.dumps(run(),indent=2,ensure_ascii=False))
