"""Read-only current broker reference; no trading calls."""
import json
from datetime import datetime, timezone
from pathlib import Path
import MetaTrader5 as mt5
from mind_trader.app.backtest.financial_scenario import HISTORICAL_SYMBOLS

def collect():
    if not mt5.initialize():
        raise RuntimeError("MT5_INIT_FAILED")
    try:
        a,t=mt5.account_info(),mt5.terminal_info()
        if not a or not t or not t.connected or a.server!="FTMO-Server3" or a.currency!="USD":
            raise RuntimeError("UNAUTHORIZED_TERMINAL")
        rows=[]
        for symbol in sorted(HISTORICAL_SYMBOLS):
            s,q=mt5.symbol_info(symbol),mt5.symbol_info_tick(symbol)
            if s is None or q is None or min(q.bid,q.ask)<=0:
                rows.append(dict(symbol=symbol,status="UNAVAILABLE"))
                continue
            refs={}
            for side,action,price in (("buy",mt5.ORDER_TYPE_BUY,q.ask),("sell",mt5.ORDER_TYPE_SELL,q.bid)):
                refs[side]=dict(margin_usd=mt5.order_calc_margin(action,symbol,s.volume_min,price),
                    profit_usd=mt5.order_calc_profit(action,symbol,s.volume_min,price,price+s.trade_tick_size))
            rows.append(dict(symbol=symbol,volume=s.volume_min,bid=q.bid,ask=q.ask,
                tick_time=q.time,calc_mode=s.trade_calc_mode,swap_mode=s.swap_mode,
                swap_long=s.swap_long,swap_short=s.swap_short,triple_day=s.swap_rollover3days,
                margin_initial=s.margin_initial,margin_maintenance=s.margin_maintenance,
                references=refs))
        b=mt5.account_info()
        if not b or b.login!=a.login or b.server!=a.server or b.leverage!=a.leverage:
            raise RuntimeError("ACCOUNT_CHANGED")
        return dict(schema="FTMO_CURRENT_REFERENCE_V1",captured_at=datetime.now(timezone.utc).isoformat(),
            server=a.server,currency=a.currency,leverage=a.leverage,rows=rows,
            commission_verified=False,historical_costs_verified=False,paper_only=True,orders_sent=0)
    finally:
        mt5.shutdown()

if __name__=="__main__":
    p=Path("reports/evidence/FTMO_MONETARY_20261130/FTMO_CURRENT_REFERENCE.json")
    p.write_text(json.dumps(collect(),indent=2,allow_nan=False),encoding="utf-8")
    print(p)
