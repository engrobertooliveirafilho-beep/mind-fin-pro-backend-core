import json
from pathlib import Path
from datetime import datetime, UTC
from app.p11_edge_evidence_at_scale.engine import run as run_scale

REQUIRED_REPORTS = [
    "reports/P11.3_GLOBAL_MARKET_REGISTRY/P11.3_manifest.json",
    "reports/P11.4_DATA_COVERAGE_ENGINE/P11.4_manifest.json",
    "reports/P11.5_MULTI_MARKET_RESEARCH_GRID/P11.5_manifest.json",
    "reports/P11.6_EDGE_EVIDENCE_AT_SCALE/P11.6_manifest.json",
]


def certify():
    run_scale()
    reports = {path: Path(path).exists() for path in REQUIRED_REPORTS}

    coverage_path = Path(
        "reports/P11.4_DATA_COVERAGE_ENGINE/coverage_summary.json"
    )
    coverage = (
        json.loads(coverage_path.read_text(encoding="utf-8"))
        if coverage_path.exists() else {}
    )

    blockers = []
    if not all(reports.values()):
        blockers.append("REQUIRED_P11_REPORTS_MISSING")
    if coverage.get("certified", 0) <= 0:
        blockers.append("NO_TRUSTED_CERTIFIED_DATASETS")
    # No independently verified acquisition/provenance authority is integrated.
    blockers.append("TRUSTED_PROVENANCE_NOT_INTEGRATED")

    ok = False
    snapshot = {
        "P11_STATE_SNAPSHOT": {
            "STATUS": "P11_GLOBAL_RESEARCH_CERTIFIED" if ok else "P11_CERTIFICATION_BLOCKED",
            "BASE": "P10_CERTIFICATION_NOT_REVALIDATED",
            "CERTIFIED_DATA_SLOTS": coverage.get("certified", 0),
            "BLOCKERS": blockers,
            "REPORTS_PRESENT": reports,
            "MODULES_CERTIFIED": [],
            "LIVE": "FORBIDDEN",
            "PRODUCTION": "BLOCKED",
            "REAL_BROKER": "DISABLED",
            "FTMO_REAL": "FORBIDDEN",
            "EDGE": "NOT_PROVEN",
            "CAUSALITY": "NOT_PROVEN",
            "NEXT_PHASE": "P11_TRUSTED_PROVENANCE_INTEGRATION",
            "EXPORT_READY": True,
            "generated_at": datetime.now(UTC).isoformat(),
        }
    }

    out = Path("reports/P11.7_GLOBAL_RESEARCH_CERTIFICATION")
    out.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(snapshot, indent=2, ensure_ascii=False)
    (out / "P11_STATE_SNAPSHOT.json").write_text(payload, encoding="utf-8")
    (out / "P11.7_manifest.json").write_text(payload, encoding="utf-8")
    return snapshot


if __name__ == "__main__":
    print(json.dumps(certify(), indent=2, ensure_ascii=False))
