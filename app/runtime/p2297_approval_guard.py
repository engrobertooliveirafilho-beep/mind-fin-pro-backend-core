"""Fail-closed eligibility guard for historical P2297 candidates."""
from math import isfinite

def eligibility(family, confirmation, evidence):
    if family not in {"VWAP_REVERSION", "LIQUIDITY_SWEEP_REVERSAL"}:
        return "BLOCK_UNKNOWN_FAMILY"
    if confirmation not in {"MTF_REQUIRED", "VOLATILITY_REQUIRED"}:
        return "BLOCK_UNKNOWN_CONFIRMATION"
    if not isinstance(evidence, dict):
        return "BLOCK_MISSING_EVIDENCE"
    # Historical approvals alone never authorize execution.
    return "PAPER_WATCH_ONLY"

def segment_pass(metrics):
    if not isinstance(metrics, dict):
        return False
    n = metrics.get("trades")
    pf = metrics.get("pf")
    pnl = metrics.get("netprofit")
    return (type(n) is int and n >= 10
            and type(pf) in (int, float) and isfinite(pf) and pf >= 1.15
            and type(pnl) in (int, float) and isfinite(pnl) and pnl > 0)
