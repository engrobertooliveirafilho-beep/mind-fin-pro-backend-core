"""P2397 instrument-scoped offline memory; no runtime authority."""
from __future__ import annotations
import csv, hashlib, math
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from statistics import mean
from .p2380_de40_forward_paper_feedback_loop_and_pnl_tracking import identity

def _read(path):
    with Path(path).open(encoding="utf-8-sig",newline="") as f:
        rows=[r for r in csv.DictReader(f) if r.get("feedback_status")=="EVALUATED"]
    groups=defaultdict(list)
    for row in rows:
        if row.get("mode")!="PAPER_ONLY" or row.get("real_orders")!="FORBIDDEN" or row.get("warning")!="PAPER_FEEDBACK_PROXY_NOT_REAL_PNL": raise ValueError("UNTRUSTED_P2380_FEEDBACK")
        if row.get("learning_eligible")!="True": raise ValueError("INELIGIBLE_P2380_FEEDBACK")
        symbol,tf=identity(row); key=(symbol,tf,row.get("family") or "UNSPECIFIED",row.get("regime") or "UNSPECIFIED")
        start,end=datetime.fromisoformat(row["entry_time"]),datetime.fromisoformat(row["observation_end"])
        value=float(row["realized_r"])
        if not math.isfinite(value) or end<=start: raise ValueError("INVALID_P2380_OBSERVATION")
        groups[key].append((start,end,value,row.get("dataset_sha256")))
    return groups

def _nonoverlap(events):
    out=[]
    for item in sorted(events,key=lambda x:x[0]):
        if not out or item[0]>out[-1][1]: out.append(item)
    return out

def learn_feedback(training_path,validation_path,min_samples=30):
    if min_samples<30: raise ValueError("MINIMUM_30_OBSERVATIONS_REQUIRED")
    training,validation=_read(training_path),_read(validation_path)
    train_sha=hashlib.sha256(Path(training_path).read_bytes()).hexdigest()
    val_sha=hashlib.sha256(Path(validation_path).read_bytes()).hexdigest()
    if train_sha==val_sha: raise ValueError("IDENTICAL_VALIDATION_SOURCE")
    train_hashes=defaultdict(set); val_hashes=defaultdict(set)
    train_ends=defaultdict(list); val_starts=defaultdict(list)
    for key,events in training.items():
        instrument=(key[0],key[1]); train_hashes[instrument].update(x[3] for x in events); train_ends[instrument].extend(x[1] for x in events)
    for key,events in validation.items():
        instrument=(key[0],key[1]); val_hashes[instrument].update(x[3] for x in events); val_starts[instrument].extend(x[0] for x in events)
    for instrument,hashes in train_hashes.items():
        if hashes & val_hashes.get(instrument,set()): raise ValueError("TRAIN_VALIDATION_DATASET_REUSED")
        starts=val_starts.get(instrument,[]); ends=train_ends.get(instrument,[])
        if starts and ends and min(starts)<=max(ends): raise ValueError("TRAIN_VALIDATION_TEMPORAL_OVERLAP")
    memory=[]
    for key,events in sorted(training.items()):
        train=_nonoverlap(events); n=len(train)
        prior=mean(x[2] for x in train[:n//2]) if n>=2 else None
        recent=mean(x[2] for x in train[n//2:]) if n else None
        degraded=n>=2*min_samples and recent<0 and recent<prior
        test=_nonoverlap(validation.get(key,[]))
        validation_mean=mean(x[2] for x in test) if test else None
        status="INSUFFICIENT_EVIDENCE"
        if degraded and len(test)>=min_samples: status="SUPPORTED_OFFLINE" if validation_mean<0 else "REJECTED_OFFLINE"
        memory.append({"symbol":key[0],"timeframe":key[1],"family":key[2],"regime":key[3],"training_count":n,
            "prior_expectancy_r":prior,"recent_expectancy_r":recent,"degraded":degraded,
            "hypothesis":"QUARANTINE_CONTEXT" if degraded else "KEEP_OBSERVING","validation_count":len(test),
            "validation_expectancy_r":validation_mean,"validation_status":status,"allowed_for_runtime":False})
    return {"memory":memory,"training_sha256":train_sha,"validation_sha256":val_sha,
        "independence_certified":False,"allowed_for_runtime":False,"risk_changes_allowed":False}
