import math

def simulate_fill(order, spread=0.0, slippage=0.0, commission=0.0):
    def reject(reason):
        return {"filled": False, "decision": reason,
                "production": "BLOCKED", "live": "FORBIDDEN"}

    values = (
        order.get("entry"), order.get("stop"),
        order.get("target"), spread, slippage, commission
    )

    try:
        valid = all(
            type(v) in (int, float) and math.isfinite(v)
            for v in values
        )
    except (TypeError, ValueError, OverflowError):
        valid = False

    if not valid:
        return reject("FILL_REJECT_INVALID_NUMERIC_INPUT")

    entry, stop, target, spread, slippage, commission = values

    if min(entry, stop, target) <= 0:
        return reject("FILL_REJECT_INVALID_PRICE")

    if min(spread, slippage, commission) < 0:
        return reject("FILL_REJECT_INVALID_COST")

    side = order.get("side", "BUY")

    if not isinstance(side, str):
        return reject("FILL_REJECT_INVALID_SIDE")

    side = side.upper()

    if side == "BUY":
        fill_price = entry + spread/2 + slippage
        geometry = stop < fill_price < target
    elif side == "SELL":
        fill_price = entry - spread/2 - slippage
        geometry = target < fill_price < stop
    else:
        return reject("FILL_REJECT_INVALID_SIDE")

    if not math.isfinite(fill_price) or fill_price <= 0:
        return reject("FILL_REJECT_INVALID_FILL_PRICE")

    if not geometry:
        return reject("FILL_REJECT_INVALID_GEOMETRY")

    return {
        "filled":True,
        "decision":"FILL_SIMULATED",
        "side":side,
        "requested_entry":entry,
        "fill_price":fill_price,
        "spread":spread,
        "slippage":slippage,
        "commission":commission,
        "production":"BLOCKED",
        "live":"FORBIDDEN",
        "edge_claim":"NONE"
    }
