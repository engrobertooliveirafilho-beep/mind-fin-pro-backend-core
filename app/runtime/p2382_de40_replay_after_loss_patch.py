from __future__ import annotations

import argparse, csv, json
from collections import defaultdict
from pathlib import Path
from typing import Dict, List


MISSION = "P2382_DE40_REPLAY_AFTER_LOSS_PATCH"
MODE = "PAPER_ONLY"
REAL_ORDERS = "FORBIDDEN"
FTMO_REAL = "FORBIDDEN"


def sniff(path: Path) -> str:
    first = path.read_text(encoding="utf-8-sig", errors="ignore")[:4096].splitlines()[0]
    return ";" if first.count(";") > first.count(",") else ","


def load_csv(path: Path) -> List[Dict]:
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f, delimiter=sniff(path)))


def write_csv(path: Path, rows: List[Dict]):
    fields = sorted({k for r in rows for k in r.keys()}) if rows else ["empty"]
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)


def fnum(v, d=0.0) -> float:
    try:
        if v is None or str(v).strip() == "":
            return d
        return float(str(v).replace(",", ".").strip())
    except Exception:
        return d


def max_dd(results: List[float]) -> float:
    eq = 0.0
    peak = 0.0
    dd = 0.0
    for r in results:
        eq += r
        peak = max(peak, eq)
        dd = min(dd, eq - peak)
    return abs(dd)


def classify(row: Dict) -> str:
    r = fnum(row.get("realized_r"))
    pf_proxy = fnum(row.get("profit_factor_proxy"))
    exp_proxy = fnum(row.get("expectancy_r_proxy"))

    if r > 0 and pf_proxy >= 1.5 and exp_proxy > 0:
        return "PROMOTE_AFTER_PATCH_REPLAY"
    if r >= 0 and pf_proxy >= 1.1:
        return "OBSERVE_AFTER_PATCH_REPLAY"
    return "REJECT_AFTER_PATCH_REPLAY"


def aggregate(rows: List[Dict], keys: List[str]) -> List[Dict]:
    groups = defaultdict(list)

    for r in rows:
        k = tuple(r.get(x, "") for x in keys)
        groups[k].append(r)

    out = []
    for k, arr in groups.items():
        results = [fnum(x.get("realized_r")) for x in arr]
        wins = [x for x in results if x > 0]
        losses = [x for x in results if x < 0]
        gross_win = sum(wins)
        gross_loss = abs(sum(losses))
        pf = gross_win / gross_loss if gross_loss > 0 else (999.0 if gross_win > 0 else 0.0)
        expectancy = sum(results) / len(results) if results else 0
        dd = max_dd(results)

        if len(arr) >= 20 and expectancy > 0 and pf >= 1.5 and dd <= max(8, len(arr) * 0.35):
            decision = "PROMOTE_GROUP_AFTER_PATCH"
        elif len(arr) >= 10 and expectancy > -0.03 and pf >= 1.1:
            decision = "OBSERVE_GROUP_AFTER_PATCH"
        else:
            decision = "REJECT_GROUP_AFTER_PATCH"

        row = {keys[i]: k[i] for i in range(len(keys))}
        row.update({
            "samples": len(arr),
            "wins": len(wins),
            "losses": len(losses),
            "win_rate": round(len(wins) / len(arr), 6) if arr else 0,
            "gross_win_r": round(gross_win, 6),
            "gross_loss_r": round(gross_loss, 6),
            "expectancy_r": round(expectancy, 6),
            "profit_factor": round(pf, 6),
            "max_drawdown_r": round(dd, 6),
            "avg_mae_r": round(sum(fnum(x.get("mae_r")) for x in arr) / len(arr), 6) if arr else 0,
            "avg_mfe_r": round(sum(fnum(x.get("mfe_r")) for x in arr) / len(arr), 6) if arr else 0,
            "decision": decision,
        })
        out.append(row)

    return sorted(
        out,
        key=lambda x: (
            x["decision"] == "PROMOTE_GROUP_AFTER_PATCH",
            x["decision"] == "OBSERVE_GROUP_AFTER_PATCH",
            x["expectancy_r"],
            x["profit_factor"],
            x["samples"],
        ),
        reverse=True,
    )


def run(feedback_path: Path, outdir: Path, cutoff: str) -> Dict:
    import math
    from datetime import datetime, timezone
    def stamp(v):
        t = datetime.fromisoformat(v.replace("Z", "+00:00"))
        if t.tzinfo is None:
            raise ValueError("Timezone required")
        return t.astimezone(timezone.utc)
    boundary = stamp(cutoff)
    rows = load_csv(feedback_path)
    train, future = [], []
    seen = set()
    for r in rows:
        if r.get("feedback_status") != "EVALUATED":
            continue
        if r.get("mode") != MODE or r.get("real_orders") != REAL_ORDERS or str(r.get("cost_model_applied")).lower() != "true":
            raise ValueError("Invalid PAPER provenance")
        key = tuple(r[k] for k in ("symbol", "timeframe", "time", "dataset_sha256", "family", "direction"))
        if not all(key) or key in seen:
            raise ValueError("Missing or duplicate identity")
        seen.add(key)
        start, end = stamp(r["entry_time"]), stamp(r["observation_end"])
        if end < start or not math.isfinite(float(r["realized_r"])):
            raise ValueError("Invalid outcome")
        if end < boundary and str(r.get("learning_eligible")).lower() == "true":
            train.append(r)
        elif start >= boundary and stamp(r["time"]) >= boundary:
            future.append(r)
    if not train or not future:
        raise ValueError("Independent windows required")
    def group(r):
        return (r["symbol"], r["family"], r["timeframe"])
    groups = defaultdict(list)
    for r in train:
        groups[group(r)].append(float(r["realized_r"]))
    blocked = {k for k,v in groups.items() if len(v)>=20 and sum(x<0 for x in v)/len(v)>=.65 and sum(v)<0}
    future.sort(key=lambda r:(stamp(r["observation_end"]),group(r),r["time"]))
    ledger = [dict(r, baseline_r=float(r["realized_r"]), patched_r=0.0 if group(r) in blocked else float(r["realized_r"]), patch_blocked=group(r) in blocked) for r in future]
    def metrics(v):
        loss = -sum(x for x in v if x<0)
        gain = sum(x for x in v if x>0)
        return dict(net_r=sum(v), expectancy_r=sum(v)/len(v), profit_factor=gain/loss if loss else None, closed_outcome_drawdown_r=max_dd(v))
    base = metrics([r["baseline_r"] for r in ledger])
    patch = metrics([r["patched_r"] for r in ledger])
    kept = sum(not r["patch_blocked"] for r in ledger)
    improved = len(ledger)>=100 and kept>=50 and patch["net_r"]>max(0,base["net_r"]) and patch["profit_factor"] is not None and base["profit_factor"] is not None and patch["profit_factor"]>max(1,base["profit_factor"]) and patch["closed_outcome_drawdown_r"]<base["closed_outcome_drawdown_r"]
    outdir.mkdir(parents=True,exist_ok=True)
    write_csv(outdir/"paired_oos_ledger.csv",ledger)
    payload=dict(mission=MISSION,mode=MODE,real_orders=REAL_ORDERS,cutoff=cutoff,train_count=len(train),future_count=len(ledger),kept=kept,blocked_rules=len(blocked),baseline=base,patched=patch,improvement_observed=improved,status="OOS_IMPROVEMENT_CANDIDATE" if improved else "REJECT_OR_OBSERVE",promotion_authorized=False,portfolio_drawdown_certified=False)
    (outdir/"summary.json").write_text(json.dumps(payload,indent=2),encoding="utf-8")
    return payload

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--feedback",required=True)
    p.add_argument("--outdir",required=True)
    p.add_argument("--cutoff",required=True)
    a=p.parse_args()
    print(json.dumps(run(Path(a.feedback),Path(a.outdir),a.cutoff),indent=2))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
