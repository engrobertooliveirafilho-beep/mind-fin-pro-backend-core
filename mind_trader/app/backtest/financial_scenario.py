"""Explicit PAPER financial scenarios; never broker-certified costs."""
from decimal import Decimal
from .causal_financial_authority import load_ftmo_contract_metadata, validate_quote_time

def number(x):
    if isinstance(x, bool):
        raise ValueError("INVALID_NUMBER")
    d = Decimal(str(x))
    if not d.is_finite():
        raise ValueError("INVALID_NUMBER")
    return d

def convert(amount, currency, quote, epoch, max_age):
    if currency == "USD":
        return amount
    if quote is None:
        raise ValueError("FX_REQUIRED")
    validate_quote_time(epoch, quote["epoch"], max_age)
    bid, ask = number(quote["bid"]), number(quote["ask"])
    if bid <= 0 or ask < bid:
        raise ValueError("INVALID_FX")
    if quote["pair"] == currency + "USD":
        return amount * (bid if amount >= 0 else ask)
    if quote["pair"] == "USD" + currency:
        return amount / (ask if amount >= 0 else bid)
    raise ValueError("FX_PAIR_MISMATCH")

def trade_scenario(metadata_path, *, symbol, side, lots, entry, exit,
                   commission_per_lot_side_usd, margin_required_usd,
                   swap_cash_usd, epoch, fx_quote=None, max_age=900):
    """Linear Forex/CFD PnL scenario. Margin and swap are explicit external
    scenario inputs, not inferred from zero metadata or broker certification."""
    spec = load_ftmo_contract_metadata(metadata_path, symbol=symbol)
    if side not in ("BUY", "SELL"):
        raise ValueError("INVALID_SIDE")
    v, a, b, fee, margin, swap = map(number, (lots, entry, exit,
        commission_per_lot_side_usd, margin_required_usd, swap_cash_usd))
    lo, hi, step = map(number, (spec["volume_min"], spec["volume_max"], spec["volume_step"]))
    if not lo <= v <= hi or (v-lo) % step or min(a,b,margin) <= 0 or fee < 0:
        raise ValueError("INVALID_SCENARIO")
    gross = (b-a) * v * number(spec["trade_contract_size"])
    if side == "SELL":
        gross = -gross
    usd = convert(gross, spec["profit_currency"], fx_quote, epoch, max_age)
    commission = fee*v*2
    return {"symbol":symbol,"gross_native":str(gross),"gross_usd":str(usd),
            "commission_usd":str(commission),"swap_usd":str(swap),
            "margin_required_usd":str(margin),"net_usd":str(usd-commission+swap),
            "basis":"EXPLICIT_LINEAR_PAPER_SCENARIO","paper_only":True,
            "monetary_authority_verified":False,"promotion_allowed":False}
