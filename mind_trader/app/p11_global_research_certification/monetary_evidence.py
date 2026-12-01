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
