from __future__ import annotations
from math import isfinite

def institutional_targets(ctx: dict) -> dict:
    try:
        return _institutional_targets(ctx)
    except (ValueError, TypeError, KeyError, OverflowError):
        return {"approved":False,"decision":"BLOCK_INVALID_INPUT","mode":"PAPER_ONLY","real_orders":"FORBIDDEN"}

def _institutional_targets(ctx: dict) -> dict:
    entry=float(ctx["entry"])
    stop=float(ctx["stop"])
    side=str(ctx["side"]).upper()
    swing_high=float(ctx.get("swing_high", entry))
    swing_low=float(ctx.get("swing_low", entry))
    atr=float(ctx.get("atr", 0))
    session_high=float(ctx.get("session_high", swing_high))
    session_low=float(ctx.get("session_low", swing_low))
    liquidity_high=float(ctx.get("liquidity_high", session_high))
    liquidity_low=float(ctx.get("liquidity_low", session_low))
    vwap=float(ctx.get("vwap", entry))
    round_number=float(ctx.get("round_number", entry))

    if side not in {"BUY", "SELL"} or not all(isfinite(v) and v > 0 for v in (entry, stop, swing_high, swing_low, session_high, session_low, liquidity_high, liquidity_low, vwap, round_number)) or not isfinite(atr) or atr < 0:
        raise ValueError("INVALID_MARKET_INPUT")
    if (side == "BUY" and stop >= entry) or (side == "SELL" and stop <= entry) or swing_high < swing_low or session_high < session_low or liquidity_high < liquidity_low:
        raise ValueError("INVALID_MARKET_STRUCTURE")
    risk=abs(entry-stop)
    if risk<=0:
        return {"approved":False,"decision":"BLOCK_INVALID_RISK","mode":"PAPER_ONLY","real_orders":"FORBIDDEN"}

    move=abs(swing_high-swing_low)

    if side=="BUY":
        candidates=[
            entry + move*1.618,
            entry + move*2.618,
            session_high,
            liquidity_high,
            vwap + atr*2,
            entry + atr*2,
            round_number
        ]
        candidates=[x for x in candidates if x>entry]
        target=max(candidates) if candidates else entry
        rr=(target-entry)/risk
        partial_1=entry+risk
        partial_2=entry+risk*2
    else:
        candidates=[
            entry - move*1.618,
            entry - move*2.618,
            session_low,
            liquidity_low,
            vwap - atr*2,
            entry - atr*2,
            round_number
        ]
        candidates=[x for x in candidates if x<entry]
        target=min(candidates) if candidates else entry
        rr=(entry-target)/risk
        partial_1=entry-risk
        partial_2=entry-risk*2

    if not isfinite(rr) or not isfinite(target) or target <= 0:
        raise ValueError("INVALID_TARGET")
    # Approval uses unrounded risk/reward.

    if rr < 2:
        decision="BLOCK_TARGET_BELOW_2R"
    elif rr < 3:
        decision="APPROVED_STANDARD"
    elif rr < 5:
        decision="APPROVED_PRIORITY"
    else:
        decision="APPROVED_INSTITUTIONAL"

    return {
        "side":side,
        "entry":entry,
        "stop":stop,
        "risk":round(risk,4),
        "target":round(target,4),
        "rr":rr,
        "partial_1R":round(partial_1,4),
        "partial_2R":round(partial_2,4),
        "approved":rr>=2,
        "decision":decision,
        "target_sources":"FIBO|LIQUIDITY|SESSION_HIGH_LOW|VWAP|ATR|ROUND_NUMBER",
        "target_min_rr":2.0,
        "target_priority_rr":3.0,
        "target_institutional_rr":5.0,
        "mode":"PAPER_ONLY",
        "real_orders":"FORBIDDEN",
        "ftmo_real":"FORBIDDEN"
    }

def health() -> dict:
    return {
        "status":"OK",
        "engine":"P2366_INSTITUTIONAL_TARGETING_ENGINE",
        "target_min_rr":2.0,
        "mode":"PAPER_ONLY",
        "real_orders":"FORBIDDEN",
        "ftmo_real":"FORBIDDEN"
    }
