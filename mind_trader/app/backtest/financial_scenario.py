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


HISTORICAL_SYMBOLS = frozenset(["ADAUSD","AUDCAD","AUDCHF","AUDJPY","AUDNZD","AUDUSD","AUS200.cash","BTCUSD","CADCHF","CADJPY","CHFJPY","COCOA.c","COFFEE.c","DASHUSD","DOGEUSD","DOTUSD","ETHUSD","EU50.cash","EURAUD","EURCAD","EURCHF","EURGBP","EURJPY","EURNZD","EURUSD","GBPAUD","GBPCAD","GBPCHF","GBPJPY","GBPNZD","GBPUSD","GER40.cash","HK50.cash","JP225.cash","LTCUSD","NEOUSD","NZDCAD","NZDCHF","NZDJPY","NZDUSD","SOYBEAN.c","UK100.cash","UKOIL.cash","US100.cash","US2000.cash","US30.cash","US500.cash","USDCAD","USDCHF","USDJPY","USOIL.cash","WHEAT.c","XAGUSD","XAUUSD","XMRUSD","XPDUSD","XPTUSD","XRPUSD"])

def bind_contract_providers(metadata_path, *, symbol, lots, leverage,
                            margin_rate, margin_fx, swap_fx,
                            rollover_events, annual_days=None,
                            cfd_tick_price=None, ftmo_rates_path=None):
    """Bind current sealed specifications to explicit PAPER assumptions.
    Calendar callback returns (MT5 weekday, reference price) for each
    rollover in (start, end]. FX callbacks convert native amounts to USD.
    Neither callback nor current metadata proves historical broker costs."""
    from .causal_financial_authority import sealed_bytes, FTMO_METADATA_SHA256
    import json
    if symbol not in HISTORICAL_SYMBOLS:
        raise ValueError("OUTSIDE_RECONCILED_UNIVERSE")
    spec = load_ftmo_contract_metadata(metadata_path, symbol=symbol)
    doc = json.loads(sealed_bytes(metadata_path, FTMO_METADATA_SHA256))
    row = next(r for r in doc["symbols"] if r["name"] == symbol)
    v = number(lots)
    lo, hi, step = map(number,(spec["volume_min"],spec["volume_max"],spec["volume_step"]))
    if not lo <= v <= hi or (v-lo)%step:
        raise ValueError("INVALID_VOLUME")
    if not all(callable(x) for x in (margin_fx,swap_fx,rollover_events)):
        raise ValueError("MISSING_SCENARIO_PROVIDER")
    if ftmo_rates_path is not None:
        import csv, io
        raw = sealed_bytes(ftmo_rates_path, "424ea1dbe70f1fc74e386d707581d8db865fb9b7161c30f1529c722461421071")
        rates = list(csv.DictReader(io.StringIO(raw.decode('ascii'))))
        selected = [x for x in rates if x['symbol']==symbol and x['side']=='ORDER_TYPE_BUY']
        if len(selected)!=9 or any(x['rate_ok']!='true' for x in selected):
            raise ValueError('INVALID_FTMO_RATE_EVIDENCE')
        values = {(number(x['initial_rate']),number(x['leverage'])) for x in selected}
        if len(values)!=1 or next(iter(values))!=(number(margin_rate),number(leverage)):
            raise ValueError('FTMO_RATE_MISMATCH')
    def margin(price, ts):
        if ftmo_rates_path is not None:
            native = ftmo_margin_native(mode=spec['trade_calc_mode'],lots=v,
                contract_size=spec['trade_contract_size'],price=price,
                leverage=leverage,initial_rate=margin_rate)
            return float(number(margin_fx(native,row['currency_margin'],ts)))
        native = margin_scenario(mode=spec["trade_calc_mode"],lots=v,
            contract_size=spec["trade_contract_size"],price=price,
            leverage=leverage,margin_rate=margin_rate,
            tick_price=cfd_tick_price,tick_size=spec["trade_tick_size"])
        return float(number(margin_fx(native,row["currency_margin"],ts)))
    def rollover(start,end,entry):
        total = Decimal(0)
        for weekday,price in rollover_events(start,end):
            native = rollover_scenario(mode=row["swap_mode"],lots=v,
                contract_size=spec["trade_contract_size"],point=spec["point"],
                price=price,swap_rate=row["swap_long"],weekday=weekday,
                triple_weekday=row["swap_rollover3days"],annual_days=annual_days)
            total += number(swap_fx(native,spec["profit_currency"],end))
        return float(total)
    return margin, rollover


def ftmo_margin_native(*, mode, lots, contract_size, price, leverage, initial_rate):
    """Current FTMO reference convention, not historical broker authority."""
    v,c,p,l,r = map(number,(lots,contract_size,price,leverage,initial_rate))
    if min(v,c,p,l,r)<=0:
        raise ValueError("INVALID_FTMO_MARGIN")
    if mode == 0:
        return v*c*r/l
    if mode == 4:
        return v*c*p*r/100
    raise ValueError("UNSUPPORTED_MARGIN_MODE")


def ftmo_margin_usd(*, currency, quote, epoch, max_age=900, **inputs):
    native = ftmo_margin_native(**inputs)
    # Margin is a funding requirement, not proceeds from a sale.
    return -convert(-native,currency,quote,epoch,max_age)


def scheduled_rollovers(*, timezone_name, hour, minute, weekdays, price_at):
    """Explicit PAPER calendar; price_at must supply causal event prices."""
    from datetime import datetime, timedelta, time, timezone
    from zoneinfo import ZoneInfo
    zone = ZoneInfo(timezone_name)
    days = frozenset(weekdays)
    if not days or not days <= set(range(7)) or not callable(price_at):
        raise ValueError("INVALID_ROLLOVER_CALENDAR")
    clock = time(hour, minute)
    def events(start, end):
        a,b = (datetime.fromisoformat(x.replace("Z","+00:00")) for x in (start,end))
        if a.tzinfo is None or b.tzinfo is None or b<a:
            raise ValueError("INVALID_ROLLOVER_INTERVAL")
        day = a.astimezone(zone).date()
        last = b.astimezone(zone).date()
        while day <= last:
            event = datetime.combine(day,clock,zone)
            weekday = (day.weekday()+1)%7
            if weekday in days and a < event.astimezone(timezone.utc) <= b:
                yield weekday, price_at(event.timestamp())
            day += timedelta(days=1)
    return events


def ftmo_hypothetical_profit_usd(*, symbol, side, lots, contract_size, entry, exit):
    """Replicate current MT5 hypothetical profit for USD-base Forex pairs.
    Not a historical FX quote or proof of realized broker settlement."""
    if symbol not in ("USDCAD", "USDCHF", "USDJPY") or side not in ("BUY","SELL"):
        raise ValueError("UNSUPPORTED_HYPOTHETICAL_FX")
    v,c,a,b = map(number,(lots,contract_size,entry,exit))
    if min(v,c,a,b)<=0:
        raise ValueError("INVALID_HYPOTHETICAL_FX")
    return (b-a)*v*c*(1 if side=="BUY" else -1)/b


def mt5_hypothetical_cross_profit(amount, currency, quote, epoch, max_age=900):
    """Candidate MT5 reference convention; not historical settlement."""
    amount = number(amount)
    if currency == "USD":
        return amount
    if quote is None:
        raise ValueError("FX_REQUIRED")
    validate_quote_time(epoch, quote["epoch"], max_age)
    bid, ask = number(quote["bid"]), number(quote["ask"])
    if bid <= 0 or ask < bid:
        raise ValueError("INVALID_FX")
    if quote["pair"] == currency + "USD":
        return amount * (ask if amount >= 0 else bid)
    if quote["pair"] == "USD" + currency:
        return amount / (bid if amount >= 0 else ask)
    raise ValueError("FX_PAIR_MISMATCH")


def mt5_reference_profit(*, mode, symbol, side, lots, contract_size, entry, exit, currency, quote, epoch):
    """Current hypothetical reference, never historical settlement."""
    if mode not in (0,4) or side not in ("BUY","SELL"):
        raise ValueError("INVALID_REFERENCE_MODE")
    v,c,a,b=map(number,(lots,contract_size,entry,exit))
    if min(v,c,a,b)<=0:
        raise ValueError("INVALID_REFERENCE_INPUT")
    gross=(b-a)*v*c*(1 if side=="BUY" else -1)
    if mode==0 and symbol=="USD"+currency and currency!="USD":
        return gross/b
    if mode==0:
        return mt5_hypothetical_cross_profit(gross,currency,quote,epoch)
    return convert(gross,currency,quote,epoch,900)


def mt5_reference_margin(*, mode, symbol, currency, quote, epoch, side="BUY", **inputs):
    """Current hypothetical MT5 margin; not historical settlement."""
    if side not in ("BUY", "SELL"):
        raise ValueError("INVALID_SIDE")
    native=ftmo_margin_native(mode=mode,**inputs)
    if mode==0 and currency!="USD" and symbol==currency+"USD":
        return native*number(inputs["price"])
    return mt5_hypothetical_cross_profit(native if side=="BUY" else -native,currency,quote,epoch) * (1 if side=="BUY" else -1)


def mt5_margin_snapshot_math(*, mode, symbol, currency, side, pair, bid, ask, **inputs):
    """Arithmetic only for bracketed reference observations; no causal authority."""
    if side not in ("BUY","SELL"):
        raise ValueError("INVALID_SIDE")
    native=ftmo_margin_native(mode=mode,**inputs)
    b,a=map(number,(bid,ask))
    if b<=0 or a<b or pair not in (currency+"USD","USD"+currency):
        raise ValueError("INVALID_FX")
    if mode==0 and symbol==currency+"USD":
        return native*number(inputs["price"])
    if pair==currency+"USD":
        return native*(a if side=="BUY" else b)
    return native/(b if side=="BUY" else a)
