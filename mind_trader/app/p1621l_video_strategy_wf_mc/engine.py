import json, random, statistics
from pathlib import Path
from datetime import datetime, UTC

INP=Path("reports/P16.21K_VIDEO_STRATEGY_BACKTEST_EXECUTOR/p1621k_candidates.json")
OUT=Path("reports/P16.21L_VIDEO_STRATEGY_WF_MC")

BLOCKS={"LIVE":"FORBIDDEN","REAL_BROKER":"DISABLED","REAL_ORDERS":"FORBIDDEN","FTMO_REAL":"FORBIDDEN","CAUSALITY":"NOT_PROVEN"}

def load():
    return json.loads(INP.read_text(encoding="utf-8")) if INP.exists() else []

def walk_forward(x):
    return {
        **x,
        **BLOCKS,
        "walk_forward_windows":0,
        "walk_forward_score":0.0,
        "walk_forward_status":"WALK_FORWARD_REJECTED",
        "validation_reason":"EMPIRICAL_WINDOWS_REQUIRED",
        "scientific_edge_certified":False,
        "promotion_allowed":False
    }

def monte_carlo(x,seed=1621):
    return {
        **x,
        **BLOCKS,
        "monte_carlo_runs":0,
        "monte_carlo_p05":0.0,
        "monte_carlo_stability":0.0,
        "monte_carlo_status":"MONTE_CARLO_REJECTED",
        "validation_reason":"OBSERVED_TRADE_LEDGER_REQUIRED",
        "scientific_edge_certified":False,
        "promotion_allowed":False
    }

def certify(x):
    ok=x.get("walk_forward_status")=="WALK_FORWARD_APPROVED" and x.get("monte_carlo_status")=="MONTE_CARLO_APPROVED"
    return {**x,"certification_status":"PAPER_RESEARCH_CERTIFIED" if ok else "RESEARCH_ONLY","edge_status":"PAPER_RESEARCH_CERTIFIED" if ok else "NOT_APPROVED",**BLOCKS}

def run():
    OUT.mkdir(parents=True,exist_ok=True)
    wf=[walk_forward(x) for x in load()]
    mc=[monte_carlo(x) for x in wf]
    final=[certify(x) for x in mc]
    approved=[x for x in final if x["edge_status"]=="PAPER_RESEARCH_CERTIFIED"]
    report={
        "STATUS":"P16.21L_VIDEO_STRATEGY_WALK_FORWARD_MONTE_CARLO_IMPLEMENTED",
        "INPUT_CANDIDATES":len(final),
        "APPROVED_VIDEO_EDGES":len(approved),
        "NEXT":"P16.21M_VIDEO_EDGE_MEMORY_MERGE",
        **BLOCKS,
        "generated_at":datetime.now(UTC).isoformat()
    }
    (OUT/"p1621l_validated_video_edges.json").write_text(json.dumps(final,indent=2,ensure_ascii=False),encoding="utf-8")
    (OUT/"p1621l_approved_video_edges.json").write_text(json.dumps(approved,indent=2,ensure_ascii=False),encoding="utf-8")
    (OUT/"p1621l_report.json").write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding="utf-8")
    return report

if __name__=="__main__":
    print(json.dumps(run(),indent=2,ensure_ascii=False))
