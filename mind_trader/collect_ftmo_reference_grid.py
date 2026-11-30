"""Read-only multi-volume MT5 reference grid."""
import json
from decimal import Decimal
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
            if not s or not q or min(q.bid,q.ask)<=0:
                rows.append(dict(symbol=symbol,status="UNAVAILABLE"))
                continue
            lo,hi,step=map(lambda x:Decimal(str(x)),(s.volume_min,s.volume_max,s.volume_step))
            volumes=sorted(set(min(lo+n*step,lo+((hi-lo)//step)*step) for n in (0,9,99)))
            cases=[]
            for v in volumes:
                for side,action,price in (("BUY",mt5.ORDER_TYPE_BUY,q.ask),("SELL",mt5.ORDER_TYPE_SELL,q.bid)):
                    margin=mt5.order_calc_margin(action,symbol,float(v),price)
                    profits=[]
                    for n in (100,1000,10000):
                        end=float(Decimal(str(price))+n*Decimal(str(s.trade_tick_size)))
                        profits.append(dict(ticks=n,exit=end,usd=mt5.order_calc_profit(action,symbol,float(v),price,end)))
                    cases.append(dict(side=side,volume=float(v),entry=price,margin_usd=margin,profits=profits))
            rows.append(dict(symbol=symbol,spec=s._asdict(),quote=q._asdict(),cases=cases))
        fx={}
        for name in ("EURUSD","GBPUSD","AUDUSD","NZDUSD","USDCAD","USDCHF","USDJPY","USDHKD"):
            q=mt5.symbol_info_tick(name)
            fx[name]=q._asdict() if q else None
        b=mt5.account_info()
        if not b or (b.login,b.server,b.leverage)!=(a.login,a.server,a.leverage):
            raise RuntimeError("ACCOUNT_CHANGED")
        return dict(schema="FTMO_REFERENCE_GRID_V1",captured_at=datetime.now(timezone.utc).isoformat(),
            server=a.server,currency=a.currency,leverage=a.leverage,rows=rows,fx=fx,
            independent_margin_rates_available=False,commission_verified=False,
            historical_costs_verified=False,paper_only=True,orders_sent=0)
    finally:
        mt5.shutdown()

if __name__=="__main__":
    p=Path("reports/evidence/FTMO_MONETARY_20261130/FTMO_REFERENCE_GRID.json")
    p.write_bytes(json.dumps(collect(),indent=2,allow_nan=False).encode("utf-8"))
    print(p)
