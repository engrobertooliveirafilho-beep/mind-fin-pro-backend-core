import csv
import io
from decimal import Decimal
from pathlib import Path
from ..backtest.financial_scenario import mt5_margin_snapshot_math
from ..backtest.causal_financial_authority import sealed_bytes

SHA = "6453d66ccdbefc19eb85f7bcc566059ca51eaf1e117e0e9762478287b84a0886"

def margin_evidence(path):
    rows=list(csv.DictReader(io.StringIO(sealed_bytes(path,SHA).decode("ascii"))))
    keys={(r["symbol"],r["side"],r["volume"]) for r in rows}
    if len(rows)!=186 or len(keys)!=186 or len({r["symbol"] for r in rows})!=31:
        raise ValueError("INVALID_MARGIN_COVERAGE")
    for r in rows:
        if r["ok"]!="true" or any(r[k+"_before"]!=r[k+"_after"] for k in ("bid","ask","tick")):
            raise ValueError("UNSTABLE_MARGIN_REFERENCE")
        actual=mt5_margin_snapshot_math(mode=int(r["mode"]),symbol=r["symbol"],currency=r["currency"],side=r["side"].removeprefix("ORDER_TYPE_"),pair=r["fx_pair"],bid=r["bid_before"],ask=r["ask_before"],lots=r["volume"],contract_size=r["contract_size"],price=r["entry"],leverage=r["leverage"],initial_rate=r["rate"])
        if abs(actual-Decimal(r["margin"]))>Decimal("0.005001"):
            raise ValueError("MARGIN_REFERENCE_MISMATCH")
    return {"reference_math_pass":186,"source_sha256":SHA,"historical_authority":False,"strict_temporal_certified":False,"paper_only":True,"promotion_allowed":False}


def profit_evidence(path, grid_path):
    import json
    rows=list(csv.DictReader(io.StringIO(sealed_bytes(path,"c5f2eeba1464d916bb67450a155e4babac9e86512344743258633f38e464cef1").decode("ascii"))))
    grid=json.loads(sealed_bytes(grid_path,"b9d525cedd0b31268460adbccf2310c36ad0ac468b4629123ef14404a075bc6a"))
    specs={r["symbol"]:r["spec"] for r in grid["rows"]}
    keys={(r["symbol"],r["side"],r["volume"],r["exit"]) for r in rows}
    if len(rows)!=36 or len(keys)!=36 or {r["symbol"] for r in rows}!={"EURGBP","UK100.cash"}:
        raise ValueError("INVALID_PROFIT_COVERAGE")
    for r in rows:
        if r["ok"]!="true" or any(r[k+"_before"]!=r[k+"_after"] for k in ("bid","ask","tick")) or int(r["mono_after"])<int(r["mono_before"]):
            raise ValueError("UNSTABLE_PROFIT_REFERENCE")
        s=specs[r["symbol"]]
        if r["fx_pair"]!="GBPUSD" or s["currency_profit"]!="GBP" or r["side"] not in ("ORDER_TYPE_BUY","ORDER_TYPE_SELL"):
            raise ValueError("INVALID_PROFIT_ROUTE")
        v,a,b,bid,ask=map(Decimal,(r["volume"],r["entry"],r["exit"],r["bid_before"],r["ask_before"]))
        if min(v,a,b,bid)<=0 or ask<bid:
            raise ValueError("INVALID_PROFIT_INPUT")
        gross=(b-a)*v*Decimal(str(s["trade_contract_size"]))*(1 if r["side"]=="ORDER_TYPE_BUY" else -1)
        if s["trade_calc_mode"]==0:
            actual=gross*(ask if gross>=0 else bid)
        elif s["trade_calc_mode"]==4:
            actual=gross*(bid if gross>=0 else ask)
        else:
            raise ValueError("INVALID_PROFIT_MODE")
        if abs(actual-Decimal(r["profit"]))>Decimal("0.005001"):
            raise ValueError("PROFIT_REFERENCE_MISMATCH")
    return {"reference_math_pass":36,"historical_authority":False,"strict_temporal_certified":False,"paper_only":True,"promotion_allowed":False}
