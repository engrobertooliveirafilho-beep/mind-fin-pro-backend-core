import math


def _finite_number(value):
    return type(value) in (int, float) and math.isfinite(value)


def simulate_fill(order, spread=0.0, slippage=0.0, commission=0.0):
    if not isinstance(order, dict):
        return {"filled": False, "decision": "FILL_REJECT_INVALID_ORDER"}

    numeric = {
        "entry": order.get("entry"),
        "stop": order.get("stop"),
        "target": order.get("target"),
        "risk_amount": order.get("risk_amount"),
    }
    if any(not _finite_number(value) for value in numeric.values()):
        return {"filled": False, "decision": "FILL_REJECT_INVALID_NUMERIC"}
    if any(value <= 0 for value in numeric.values()):
        return {"filled": False, "decision": "FILL_REJECT_INVALID_NUMERIC"}

    costs = {"spread": spread, "slippage": slippage, "commission": commission}
    if any(not _finite_number(value) or value < 0 for value in costs.values()):
        return {"filled": False, "decision": "FILL_REJECT_INVALID_COSTS"}

    entry = float(numeric["entry"])
    stop = float(numeric["stop"])
    target = float(numeric["target"])
    side = order.get("side", "BUY")
    if not isinstance(side, str):
        return {"filled": False, "decision": "FILL_REJECT_INVALID_SIDE"}
    side = side.upper()

    if side == "BUY":
        if not stop < entry < target:
            return {"filled": False, "decision": "FILL_REJECT_INVALID_RISK_GEOMETRY"}
        fill_price = entry + spread / 2 + slippage
    elif side == "SELL":
        if not target < entry < stop:
            return {"filled": False, "decision": "FILL_REJECT_INVALID_RISK_GEOMETRY"}
        fill_price = entry - spread / 2 - slippage
    else:
        return {"filled": False, "decision": "FILL_REJECT_INVALID_SIDE"}

    if not math.isfinite(fill_price) or fill_price <= 0:
        return {"filled": False, "decision": "FILL_REJECT_INVALID_FILL_PRICE"}

    return {
        "filled": True,
        "decision": "FILL_SIMULATED",
        "side": side,
        "requested_entry": entry,
        "fill_price": fill_price,
        "stop": stop,
        "target": target,
        "risk_amount": float(numeric["risk_amount"]),
        "spread": float(spread),
        "slippage": float(slippage),
        "commission": float(commission),
        "production": "BLOCKED",
        "live": "FORBIDDEN",
        "edge_claim": "NONE",
    }
