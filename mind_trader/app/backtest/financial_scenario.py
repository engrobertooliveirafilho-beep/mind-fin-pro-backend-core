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


def margin_scenario(*, mode, lots, contract_size, price, leverage,
                    margin_rate, tick_price=None, tick_size=None):
    """Native margin scenario; CFD index tick price and rate must be supplied
    explicitly in the appropriate margin currency."""
    v, c, p, lev, rate = map(number, (lots, contract_size, price, leverage, margin_rate))
    if min(v,c,p,lev,rate) <= 0:
        raise ValueError("INVALID_MARGIN_INPUT")
    if mode == 0:
        return v*c/lev*rate
    if mode == 4:
        t, s = number(tick_price), number(tick_size)
        if min(t,s) <= 0 or lev != 1:
            raise ValueError("INVALID_CFD_MARGIN_INPUT")
        return v*c*p*t/s*rate
    raise ValueError("UNSUPPORTED_MARGIN_MODE")

def require_free_margin(equity, used_margin, required_margin, entry_fee):
    e,u,m,f = map(number, (equity,used_margin,required_margin,entry_fee))
    if u < 0 or m <= 0 or f < 0:
        raise ValueError("INVALID_MARGIN_STATE")
    if e-u-f < m:
        raise ValueError("INSUFFICIENT_FREE_MARGIN")
    return e-u-f-m

def rollover_scenario(*, mode, lots, contract_size, point, price, swap_rate,
                      weekday, triple_weekday, annual_days=None):
    """One explicit broker-calendar rollover event; weekdays use MT5 Sunday=0.
    Result is native scenario cash, requiring separate currency conversion."""
    if type(weekday) is not int or type(triple_weekday) is not int or not (
            0 <= weekday <= 6 and 0 <= triple_weekday <= 6):
        raise ValueError("INVALID_ROLLOVER_DAY")
    v,c,p,px,r = map(number,(lots,contract_size,point,price,swap_rate))
    if min(v,c,p,px) <= 0:
        raise ValueError("INVALID_SWAP_INPUT")
    days = 3 if weekday == triple_weekday else 1
    if mode == 1:
        return v*c*p*r*days
    if mode == 5:
        basis = number(annual_days)
        if basis not in (360,365):
            raise ValueError("INVALID_SWAP_DAY_BASIS")
        return v*c*px*r*days/(100*basis)
    raise ValueError("UNSUPPORTED_SWAP_MODE")
