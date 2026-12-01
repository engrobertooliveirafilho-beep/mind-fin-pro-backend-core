import json
from pathlib import Path
from datetime import datetime, UTC
from app.p11_edge_evidence_at_scale.engine import run as run_scale

REQUIRED_REPORTS=[
 "reports/P11.3_GLOBAL_MARKET_REGISTRY/P11.3_manifest.json",
 "reports/P11.4_DATA_COVERAGE_ENGINE/P11.4_manifest.json",
 "reports/P11.5_MULTI_MARKET_RESEARCH_GRID/P11.5_manifest.json",
 "reports/P11.6_EDGE_EVIDENCE_AT_SCALE/P11.6_manifest.json"
]

def load_monetary_reference_evidence():
    from .monetary_evidence import margin_evidence, profit_evidence
    root = Path(__file__).resolve().parents[3]
    path = root / "reports/evidence/FTMO_MONETARY_20261130/FTMO_MARGIN_FX.csv"
    try:
        margin = margin_evidence(path)
        profit = profit_evidence(path.with_name("FTMO_PROFIT_FX_SUPPLEMENT.csv"),path.with_name("FTMO_REFERENCE_GRID.json"))
        return {**margin,"margin_reference_math_pass":margin["reference_math_pass"],
                "profit_reference_math_pass":profit["reference_math_pass"],
                "reference_math_pass":margin["reference_math_pass"]+profit["reference_math_pass"]}
    except (OSError, ValueError, KeyError, ArithmeticError) as exc:
        return {"reference_math_pass":0,"status":"BLOCKED","reason":type(exc).__name__,
                "historical_authority":False,"paper_only":True,"promotion_allowed":False}

def certify():
    run_scale()
    reports={p:Path(p).exists() for p in REQUIRED_REPORTS}
    # File existence does not establish research certification.
    coverage_path = Path(
        "reports/P11.4_DATA_COVERAGE_ENGINE/coverage_summary.json"
    )
    coverage = (
        json.loads(coverage_path.read_text(encoding="utf-8"))
        if coverage_path.exists() else {}
    )
    # No trusted provenance certification mechanism is integrated yet.
    ok = False
    snapshot={
        "P11_STATE_SNAPSHOT":{
            "STATUS":"P11_GLOBAL_RESEARCH_CERTIFIED" if ok else "P11_CERTIFICATION_BLOCKED",
            "BASE":"P10_CERTIFICATION_NOT_REVALIDATED",
            "CERTIFIED_DATA_SLOTS":coverage.get("certified",0),
            "BLOCKERS":["TRUSTED_PROVENANCE_NOT_INTEGRATED"],
            "REPORTS_PRESENT":reports,
            "MODULES_CERTIFIED":[],
            "MONETARY_REFERENCE_EVIDENCE":load_monetary_reference_evidence(),
            "LIVE":"FORBIDDEN",
            "PRODUCTION":"BLOCKED",
            "REAL_BROKER":"DISABLED",
            "FTMO_REAL":"FORBIDDEN",
            "EDGE":"NOT_PROVEN",
            "CAUSALITY":"NOT_PROVEN",
            "NEXT_PHASE":"P11_TRUSTED_PROVENANCE_INTEGRATION",
            "EXPORT_READY":True,
            "generated_at":datetime.now(UTC).isoformat()
        }
    }
    out=Path("reports/P11.7_GLOBAL_RESEARCH_CERTIFICATION")
    out.mkdir(parents=True,exist_ok=True)
    (out/"P11_STATE_SNAPSHOT.json").write_text(json.dumps(snapshot,indent=2,ensure_ascii=False),encoding="utf-8")
    (out/"P11.7_manifest.json").write_text(json.dumps(snapshot,indent=2,ensure_ascii=False),encoding="utf-8")
    return snapshot

if __name__=="__main__":
    print(json.dumps(certify(),indent=2,ensure_ascii=False))
