from __future__ import annotations

import argparse
import re
import math
import hashlib
import csv
import json
from collections import defaultdict
from pathlib import Path
from typing import Dict, List, Optional


MISSION = "P2380_MULTIASSET_FORWARD_PAPER_FEEDBACK_LOOP_AND_PNL_TRACKING"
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


def load_candles(path: Path, limit: Optional[int] = None) -> List[Dict]:
    rows = load_csv(path)
    out = []

    for i, r in enumerate(rows):
        out.append({
            "i": i,
            "time": r.get("time", ""),
            "open": fnum(r.get("open")),
            "high": fnum(r.get("high")),
            "low": fnum(r.get("low")),
            "close": fnum(r.get("close")),
            "tick_volume": fnum(r.get("tick_volume", r.get("volume", 0))),
            "spread_points": r.get("spread"),
        })
        if limit and len(out) >= limit:
            break

    return out


def identity(row):
    symbol = row.get("symbol", "")
    tf = row.get("timeframe", "")
    if not isinstance(symbol, str) or not re.fullmatch(r"[A-Za-z0-9_.#+-]+", symbol) or tf not in ("M1", "M5", "M15", "M30", "H1", "H4", "D1"):
        raise ValueError("Missing or invalid instrument identity")
    return symbol, tf


def dataset_for_tf(dataset_root: Path, timeframe: str, symbol: str):
    identity({"symbol": symbol, "timeframe": timeframe})
    names = {f"MT5_{symbol}_{timeframe}_raw.csv"}
    found = sorted(p for p in dataset_root.rglob("*.csv") if p.name in names and p.is_file())
    if len(found) != 1:
        raise ValueError(f"Expected one RAW dataset for {symbol}/{timeframe}; found {len(found)}")
    return found[0]


def atr(candles: List[Dict], i: int, p: int = 14):
    if i - p < 1:
        return None
    vals = []
    for x in range(i-p+1, i+1):
        c = candles[x]
        prev = candles[x-1]
        vals.append(max(
            c["high"] - c["low"],
            abs(c["high"] - prev["close"]),
            abs(c["low"] - prev["close"]),
        ))
    return sum(vals) / len(vals)


def index_for_signal(signal: Dict, candles: List[Dict]) -> int:
    identity(signal)
    t = signal.get("time")
    matches = [i for i, c in enumerate(candles) if c["time"] == t]
    if len(matches) != 1 or matches[0] < 14 or matches[0] + hold_for_timeframe(signal["timeframe"]) >= len(candles):
        raise ValueError("Missing timestamp or insufficient replay window")
    return matches[0]


def hold_for_timeframe(tf: str) -> int:
    return {
        "M1": 60,
        "M5": 48,
        "M15": 36,
        "M30": 32,
        "H1": 24,
        "H4": 18,
        "D1": 12,
    }.get(tf, 36)


def direction_mult(direction: str) -> int:
    d = str(direction).upper()
    if "BUY" in d:
        return 1
    if "SELL" in d:
        return -1
    return 0


def execution_cost_r(profile: Dict, risk: float) -> float:
    # All costs expressed in instrument price units, per round trip.
    values = [float(profile[k]) for k in ("spread", "slippage_per_side", "commission_round_trip_price")]
    if not math.isfinite(risk) or risk <= 0 or any(not math.isfinite(v) or v < 0 for v in values):
        raise ValueError("Invalid execution cost profile")
    return (values[0] + 2 * values[1] + values[2]) / risk


class RiskBudgetExceeded(ValueError):
    pass


def monetary_position(profile: Dict, risk: float) -> Dict:
    # Tick value and risk budget must use the same account currency.
    from decimal import Decimal, ROUND_FLOOR
    keys = ("point", "tick_size", "tick_value", "risk_money", "volume_min", "volume_max", "volume_step")
    vals = {k: Decimal(str(profile[k])) for k in keys}
    if any(not v.is_finite() or v <= 0 for v in vals.values()) or not math.isfinite(risk) or risk <= 0:
        raise ValueError("Invalid monetary contract")
    if vals["volume_min"] > vals["volume_max"]:
        raise ValueError("Invalid volume limits")
    per_lot = Decimal(str(risk)) / vals["tick_size"] * vals["tick_value"]
    cost_r = Decimal(str(execution_cost_r(profile, risk)))
    total_per_lot = per_lot * (1 + cost_r)
    cap = min(vals["risk_money"] / total_per_lot, vals["volume_max"])
    lots = (cap / vals["volume_step"]).to_integral_value(rounding=ROUND_FLOOR) * vals["volume_step"]
    if lots < vals["volume_min"]:
        raise RiskBudgetExceeded("Minimum lot exceeds risk budget")
    return {"lots": float(lots), "risk_money_actual": float(lots * per_lot),
            "risk_money_including_costs": float(lots * total_per_lot),
            "account_currency": profile["account_currency"]}


def simulate_feedback(signal: Dict, candles: List[Dict], cost_profile: Optional[Dict] = None) -> Dict:
    tf = signal.get("timeframe", "")
    direction = direction_mult(signal.get("direction", ""))
    idx = index_for_signal(signal, candles)
    hold = hold_for_timeframe(tf)

    if direction == 0:
        return {
            "paper_result": "NO_DIRECTION",
            "realized_r": 0,
            "mae_r": 0,
            "mfe_r": 0,
            "rr_realized": 0,
            "entry_index": idx,
            "entry_time": candles[idx]["time"] if candles else "",
        }

    a = atr(candles, idx, 14)
    if not a or a <= 0:
        raise ValueError("Invalid ATR")

    entry = candles[idx + 1]["open"]
    risk = max(a, entry * 0.0007)
    target_rr = 3.0 if "RR_3" in signal.get("rr_policy", "") else 5.0 if "RR_5" in signal.get("rr_policy", "") else 2.0

    target = entry + direction * risk * target_rr
    stop = entry - direction * risk
    partial = entry + direction * risk

    mae = 0.0
    mfe = 0.0
    partial_hit = False
    result_r = 0.0
    result = "TIME_EXIT"

    for j in range(idx + 1, min(len(candles), idx + hold + 1)):
        c = candles[j]
        favorable = c["high"] - entry if direction > 0 else entry - c["low"]
        adverse = entry - c["low"] if direction > 0 else c["high"] - entry
        mfe = max(mfe, favorable)
        mae = max(mae, adverse)

        active_stop = entry if partial_hit else stop
        stop_hit = c["low"] <= active_stop if direction > 0 else c["high"] >= active_stop
        target_hit = c["high"] >= target if direction > 0 else c["low"] <= target
        new_partial = not partial_hit and (c["high"] >= partial if direction > 0 else c["low"] <= partial)
        if stop_hit:
            result_r = 0.5 if partial_hit else -1.0
            ambiguous = target_hit or new_partial
            result = "AMBIGUOUS_STOP_FIRST" if ambiguous else ("BREAKEVEN_AFTER_PARTIAL" if partial_hit else "STOP_LOSS")
            break
        if new_partial:
            partial_hit = True
            if c["low"] <= entry if direction > 0 else c["high"] >= entry:
                result_r = 0.5
                result = "AMBIGUOUS_STOP_FIRST"
                break
        if target_hit:
            result_r = 0.5 + 0.5 * target_rr if partial_hit else target_rr
            result = "TARGET_HIT"
            break
    else:
        final = candles[min(len(candles) - 1, idx + hold)]["close"]
        move = ((final - entry) * direction) / risk
        if partial_hit:
            move = 0.5 + 0.5 * move
        result_r = max(-1.0, min(target_rr, move))
        result = "TIME_EXIT_WIN" if result_r > 0 else "TIME_EXIT_LOSS" if result_r < 0 else "TIME_EXIT_FLAT"

    monetary = {}
    if cost_profile is not None and "point" in cost_profile:
        raw_spread = float(candles[idx]["spread_points"])
        if not math.isfinite(raw_spread) or raw_spread < 0:
            raise ValueError("Invalid RAW spread")
        cost_profile = dict(cost_profile, spread=raw_spread * float(cost_profile["point"]))
        monetary = monetary_position(cost_profile, risk)
    cost_r = execution_cost_r(cost_profile, risk) if cost_profile is not None else 0.0
    if monetary:
        monetary["net_pnl_money"] = (result_r - cost_r) * monetary["risk_money_actual"]
        monetary["spread_source"] = "RAW_SIGNAL_BAR"
    return {
        **monetary,
        "paper_result": result,
        "gross_r": round(result_r, 6),
        "cost_r": round(cost_r, 6),
        "cost_model_applied": cost_profile is not None,
        "realized_r": round(result_r - cost_r, 6),
        "mae_r": round(mae / risk, 6),
        "mfe_r": round(mfe / risk, 6),
        "rr_realized": round((mfe / max(mae, 0.00001)), 6),
        "entry_index": idx + 1,
        "entry_time": candles[idx + 1]["time"],
        "observation_end": candles[idx + hold]["time"],
        "entry_price": round(entry, 5),
        "target_rr": target_rr,
        "partial_hit": partial_hit,
        "learning_eligible": result != "AMBIGUOUS_STOP_FIRST",
    }


def max_dd(results: List[float]) -> float:
    eq = 0.0
    peak = 0.0
    dd = 0.0
    for r in results:
        eq += r
        peak = max(peak, eq)
        dd = min(dd, eq - peak)
    return abs(dd)


def aggregate(rows: List[Dict], keys: List[str]) -> List[Dict]:
    keys = list(dict.fromkeys(["symbol", "timeframe"] + keys))
    groups = defaultdict(list)

    for r in rows:
        identity(r)
        if r.get("feedback_status") not in ("EVALUATED", "AMBIGUOUS") or r.get("paper_result") == "NO_DIRECTION":
            continue
        if not math.isfinite(float(r["realized_r"])):
            raise ValueError("Nonfinite feedback")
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

        if len(arr) >= 30 and expectancy > 0 and pf >= 1.5 and dd <= max(8, len(arr) * 0.35):
            decision = "OBSERVE_AFTER_FEEDBACK"
        elif len(arr) >= 15 and expectancy > -0.05 and pf >= 1.1:
            decision = "OBSERVE_AFTER_FEEDBACK"
        else:
            decision = "DEMOTE_AFTER_FEEDBACK"

        row = {keys[i]: k[i] for i in range(len(keys))}
        row.update({
            "signals": len(arr),
            "wins": len(wins),
            "losses": len(losses),
            "win_rate": round(len(wins) / len(arr), 6) if arr else 0,
            "expectancy_r": round(expectancy, 6),
            "profit_factor": round(pf, 6),
            "max_drawdown_r": round(dd, 6),
            "avg_mae_r": round(sum(fnum(x.get("mae_r")) for x in arr) / len(arr), 6) if arr else 0,
            "avg_mfe_r": round(sum(fnum(x.get("mfe_r")) for x in arr) / len(arr), 6) if arr else 0,
            "feedback_decision": decision,
        })
        out.append(row)

    return sorted(
        out,
        key=lambda x: (
            x["feedback_decision"] == "PROMOTE_AFTER_FEEDBACK",
            x["feedback_decision"] == "OBSERVE_AFTER_FEEDBACK",
            x["expectancy_r"],
            x["profit_factor"],
            x["signals"],
        ),
        reverse=True,
    )


def run(signal_bus: Path, dataset_root: Path, outdir: Path, cost_profiles: Optional[Dict] = None) -> Dict:
    outdir.mkdir(parents=True, exist_ok=True)

    signals = load_csv(signal_bus)
    if cost_profiles is None:
        raise ValueError("Explicit instrument cost profiles required")
    for symbol in {identity(sig)[0] for sig in signals}:
        if symbol not in cost_profiles:
            raise ValueError(f"Missing cost profile for {symbol}")
        execution_cost_r(cost_profiles[symbol], 1.0)
    for sig in signals:
        if sig.get("mode") != MODE or sig.get("real_orders") != REAL_ORDERS:
            raise ValueError("PAPER authority required")
    dataset_cache = {}
    dataset_meta = {}
    feedback_rows = []

    for sig in signals:
        symbol, tf = identity(sig)
        key = (symbol, tf)
        if key not in dataset_cache:
            p = dataset_for_tf(dataset_root, tf, symbol)
            dataset_cache[key] = load_candles(p, None) if p else []
            if p:
                raw = p.read_bytes()
                dataset_meta[key] = {"dataset_sha256": hashlib.sha256(raw).hexdigest(),
                                     "window_id": f"{dataset_cache[key][0]['time']}..{dataset_cache[key][-1]['time']}" if dataset_cache[key] else ""}

        candles = dataset_cache.get(key, [])
        if not candles:
            row = dict(sig)
            row.update({
                "paper_result": "SKIPPED_NO_DATASET",
                "realized_r": 0,
                "feedback_status": "SKIPPED",
            })
            feedback_rows.append(row)
            continue

        if cost_profiles is not None and symbol not in cost_profiles:
            raise ValueError(f"Missing cost profile for {symbol}")
        if sig.get("dataset_sha256") and sig["dataset_sha256"] != dataset_meta[key]["dataset_sha256"]:
            raise ValueError("OOS dataset digest mismatch")
        try:
            result = simulate_feedback(sig, candles, cost_profiles[symbol])
        except RiskBudgetExceeded as exc:
            feedback_rows.append(dict({**sig, **dataset_meta[key]}, paper_result="RISK_REJECTED",
                                      feedback_status="REJECTED_RISK", rejection_reason=str(exc),
                                      learning_eligible=False))
            continue
        row = dict(sig)
        row.update(result)
        row.update(dataset_meta.get(key, {}))
        row.update({
            "feedback_status": "SKIPPED" if result["paper_result"] == "NO_DIRECTION" else "AMBIGUOUS" if not result["learning_eligible"] else "EVALUATED",
            "mode": MODE,
            "real_orders": REAL_ORDERS,
            "ftmo_real": FTMO_REAL,
            "warning": "PAPER_FEEDBACK_PROXY_NOT_REAL_PNL",
        })
        feedback_rows.append(row)

    by_family = aggregate(feedback_rows, ["family"])
    by_timeframe = aggregate(feedback_rows, ["timeframe"])
    by_regime = aggregate(feedback_rows, ["regime"])
    by_lifecycle = aggregate(feedback_rows, ["lifecycle"])
    by_risk_tier = aggregate(feedback_rows, ["risk_tier"])
    by_family_tf = aggregate(feedback_rows, ["family", "timeframe"])

    promoted = [x for x in by_family_tf if x["feedback_decision"] == "PROMOTE_AFTER_FEEDBACK"]
    observed = [x for x in by_family_tf if x["feedback_decision"] == "OBSERVE_AFTER_FEEDBACK"]
    demoted = [x for x in by_family_tf if x["feedback_decision"] == "DEMOTE_AFTER_FEEDBACK"]

    files = {
        "feedback_all": outdir / "multiasset_forward_paper_feedback_all.csv",
        "feedback_by_family": outdir / "multiasset_feedback_by_family.csv",
        "feedback_by_timeframe": outdir / "multiasset_feedback_by_timeframe.csv",
        "feedback_by_regime": outdir / "multiasset_feedback_by_regime.csv",
        "feedback_by_lifecycle": outdir / "multiasset_feedback_by_lifecycle.csv",
        "feedback_by_risk_tier": outdir / "multiasset_feedback_by_risk_tier.csv",
        "feedback_by_family_timeframe": outdir / "multiasset_feedback_by_family_timeframe.csv",
        "promoted_after_feedback": outdir / "multiasset_promoted_after_feedback.csv",
        "observed_after_feedback": outdir / "multiasset_observed_after_feedback.csv",
        "demoted_after_feedback": outdir / "multiasset_demoted_after_feedback.csv",
        "summary_json": outdir / "summary.json",
    }

    write_csv(files["feedback_all"], feedback_rows)
    write_csv(files["feedback_by_family"], by_family)
    write_csv(files["feedback_by_timeframe"], by_timeframe)
    write_csv(files["feedback_by_regime"], by_regime)
    write_csv(files["feedback_by_lifecycle"], by_lifecycle)
    write_csv(files["feedback_by_risk_tier"], by_risk_tier)
    write_csv(files["feedback_by_family_timeframe"], by_family_tf)
    write_csv(files["promoted_after_feedback"], promoted)
    write_csv(files["observed_after_feedback"], observed)
    write_csv(files["demoted_after_feedback"], demoted)

    evaluated = [x for x in feedback_rows if x.get("feedback_status") in ("EVALUATED", "AMBIGUOUS")]
    results = [fnum(x.get("realized_r")) for x in evaluated]
    wins = [x for x in results if x > 0]
    losses = [x for x in results if x < 0]
    gross_win = sum(wins)
    gross_loss = abs(sum(losses))
    pf = gross_win / gross_loss if gross_loss else (999.0 if gross_win else 0.0)

    payload = {
        "mission": MISSION,
        "mode": MODE,
        "real_orders": REAL_ORDERS,
        "ftmo_real": FTMO_REAL,
        "signal_bus": str(signal_bus),
        "signals_loaded": len(signals),
        "signals_evaluated": len(evaluated),
        "signals_rejected_risk": sum(x.get("feedback_status") == "REJECTED_RISK" for x in feedback_rows),
        "wins": len(wins),
        "losses": len(losses),
        "win_rate": round(len(wins) / len(evaluated), 6) if evaluated else 0,
        "expectancy_r": round(sum(results) / len(results), 6) if results else 0,
        "profit_factor": round(pf, 6),
        "max_drawdown_r": None,
        "portfolio_metrics_certified": False,
        "promoted_after_feedback": len(promoted),
        "observed_after_feedback": len(observed),
        "demoted_after_feedback": len(demoted),
        "feedback_policy": {
            "real_pnl": "NOT_USED",
            "paper_proxy_pnl": "USED",
            "live_execution": "FORBIDDEN",
            "mt5_real_order": "FORBIDDEN",
        },
        "status": "EXPERIMENTAL_ONLY",
        "certification": "NOT_CERTIFIED",
        "next": "P2381_MULTIASSET_LOSS_LESSON_AUTO_PATCH_AND_MEMORY_GRAPH",
        "outputs": {k: str(v) for k, v in files.items()},
        "warning": "PAPER_FEEDBACK_ONLY_NO_REAL_ORDER_PERMISSION",
    }

    files["summary_json"].write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return payload


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--signal-bus", required=True)
    p.add_argument("--dataset-root", required=True)
    p.add_argument("--outdir", required=True)
    p.add_argument("--cost-profiles", type=Path, required=True)
    args = p.parse_args()

    result = run(Path(args.signal_bus), Path(args.dataset_root), Path(args.outdir), json.loads(args.cost_profiles.read_text(encoding="utf-8")) if args.cost_profiles else None)
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
