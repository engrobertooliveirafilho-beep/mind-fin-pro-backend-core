"""P2380 -> P2397 feedback pipeline. Research-only; fails closed without independent OOS manifest."""
from __future__ import annotations
import csv, hashlib, json, math
from collections import defaultdict
from pathlib import Path
from .p2397_paper_feedback_consumer import consume_feedback
from .p2397_meta_learning_offline import build_meta_learning
from .p2397_instrument_memory import learn_feedback

def _rows(path):
    with Path(path).open(encoding="utf-8-sig",newline="") as f: return list(csv.DictReader(f))

def _groups(rows):
    groups=defaultdict(list)
    for r in rows:
        if r.get("feedback_status")!="EVALUATED": continue
        if r.get("mode")!="PAPER_ONLY" or r.get("real_orders")!="FORBIDDEN" or r.get("warning")!="PAPER_FEEDBACK_PROXY_NOT_REAL_PNL": raise ValueError("UNTRUSTED_P2380_FEEDBACK")
        key=(r.get("symbol"),r.get("timeframe"),r.get("family") or r.get("strategy_id") or "UNSPECIFIED",r.get("regime") or "UNSPECIFIED")
        groups[key].append(r)
    return groups

def _metrics(rows):
    vals=[float(r["realized_r"]) for r in rows]
    if not vals or any(not math.isfinite(v) for v in vals): raise ValueError("INVALID_P2380_METRICS")
    wins=sum(v for v in vals if v>0); losses=abs(sum(v for v in vals if v<0))
    eq=peak=dd=0.0
    for v in vals: eq+=v; peak=max(peak,eq); dd=max(dd,peak-eq)
    return len(vals),wins/losses if losses else (999.0 if wins else 0.0),sum(vals)/len(vals),dd

def process_p2380_feedback(training_csv,validation_csv,validation_manifest,hypotheses=None):
    tp,vp=Path(training_csv),Path(validation_csv); train,valid=_groups(_rows(tp)),_groups(_rows(vp))
    td=hashlib.sha256(tp.read_bytes()).hexdigest(); vd=hashlib.sha256(vp.read_bytes()).hexdigest()
    manifest=json.loads(Path(validation_manifest).read_text(encoding="utf-8"))
    if manifest.get("out_of_sample") is not True or manifest.get("independent_validation") is not True: raise ValueError("VALIDATION_GATE_BLOCKED")
    if manifest.get("training_feedback_sha256")!=td or manifest.get("validation_feedback_sha256")!=vd: raise ValueError("VALIDATION_MANIFEST_SOURCE_HASH_MISMATCH")
    if not all(manifest.get(k) for k in ("validator_id","validation_run_id","window_id")): raise ValueError("VALIDATION_MANIFEST_INCOMPLETE")
    train_hashes=defaultdict(set); train_ends=defaultdict(list)
    for key,rows in train.items():
        instrument=(key[0],key[1])
        train_hashes[instrument].update(r.get("dataset_sha256") for r in rows)
        train_ends[instrument].extend(r.get("observation_end","") for r in rows)
    accepted=[]
    for key,rows in sorted(valid.items()):
        symbol,tf,strategy,regime=key; n,pf,exp,dd=_metrics(rows); hashes={r.get("dataset_sha256") for r in rows}
        if len(hashes)!=1 or None in hashes or "" in hashes: raise ValueError("VALIDATION_DATASET_IDENTITY_MISMATCH")
        digest=next(iter(hashes)); instrument=(symbol,tf)
        if digest in train_hashes.get(instrument,set()): raise ValueError("TRAIN_VALIDATION_DATASET_REUSED")
        times=[r.get("entry_time","") for r in rows]; ends=train_ends.get(instrument,[])
        if not times or not all(times) or (ends and min(times)<=max(ends)): raise ValueError("TRAIN_VALIDATION_TEMPORAL_OVERLAP")
        manifest_key=f"{symbol}|{tf}"
        if manifest.get("dataset_sha256_by_instrument_timeframe",{}).get(manifest_key)!=digest: raise ValueError("VALIDATION_MANIFEST_HASH_MISMATCH")
        record={"symbol":symbol,"timeframe":tf,"strategy_id":strategy,"regime":regime,"dataset_sha256":digest,
            "window_id":manifest["window_id"],"sample_count":n,"profit_factor":pf,"expectancy_r":exp,
            "max_drawdown_r":dd,"out_of_sample":True,"independent_validation":True}
        accepted.append(consume_feedback(record))
    learning=learn_feedback(tp,vp,min_samples=30)
    decision=build_meta_learning({"decision":"PROMOTE_SCORE" if accepted else "NO_PROMOTION"},hypotheses or []).evaluate()
    if decision.allowed_for_runtime or not decision.allowed_for_research: raise RuntimeError("P2397_AUTHORITY_INVARIANT_BREACH")
    return {"feedback_count":len(accepted),"instruments":sorted({x.symbol for x in accepted}),
        "fingerprints":[x.fingerprint for x in accepted],"learning_memory":learning["memory"],
        "learning_allowed_for_runtime":learning["allowed_for_runtime"],"learning_risk_changes_allowed":learning["risk_changes_allowed"],
        "decision":decision.decision,"reason":decision.reason,"runtime_authority":False,"may_change_orders":False,
        "may_change_positions":False,"may_change_risk":False,"mode":"PAPER_ONLY","real_orders":"FORBIDDEN",
        "training_sha256":td,"validation_sha256":vd}
