"""P2397 PAPER feedback consumer. Research-only; never controls orders, positions or risk."""
from __future__ import annotations
from dataclasses import dataclass
from hashlib import sha256
import json, math
from typing import Any

_ALLOWED={"symbol","timeframe","strategy_id","regime","dataset_sha256","window_id","sample_count","profit_factor","expectancy_r","max_drawdown_r","out_of_sample","independent_validation"}
_FORBIDDEN={"order","orders","position","positions","quantity","qty","risk","risk_policy","stop","stop_loss","take_profit","leverage","size","parameters","runtime_parameters"}

@dataclass(frozen=True)
class ResearchFeedback:
    symbol:str; timeframe:str; strategy_id:str; regime:str; dataset_sha256:str; window_id:str
    sample_count:int; profit_factor:float; expectancy_r:float; max_drawdown_r:float; fingerprint:str
    research_only:bool=True; runtime_authority:bool=False
    may_change_orders:bool=False; may_change_positions:bool=False; may_change_risk:bool=False

def consume_feedback(record:dict[str,Any])->ResearchFeedback:
    if not isinstance(record,dict) or set(record)!=_ALLOWED: raise ValueError("FEEDBACK_SCHEMA_REJECTED")
    if any(k.lower() in _FORBIDDEN for k in record): raise ValueError("EXECUTION_AUTHORITY_FIELD_REJECTED")
    for key in ("symbol","timeframe","strategy_id","regime","dataset_sha256","window_id"):
        if not isinstance(record[key],str) or not record[key].strip(): raise ValueError("INVALID_IDENTITY:"+key)
    digest=record["dataset_sha256"]
    if len(digest)!=64 or any(c not in "0123456789abcdefABCDEF" for c in digest): raise ValueError("INVALID_DATASET_SHA256")
    if type(record["sample_count"]) is not int or record["sample_count"]<30: raise ValueError("INSUFFICIENT_INDEPENDENT_SAMPLES")
    for key in ("profit_factor","expectancy_r","max_drawdown_r"):
        if type(record[key]) not in (int,float) or not math.isfinite(record[key]): raise ValueError("INVALID_METRIC:"+key)
    if record["profit_factor"]<0 or record["max_drawdown_r"]<0: raise ValueError("INVALID_METRIC_RANGE")
    if record["out_of_sample"] is not True or record["independent_validation"] is not True: raise ValueError("VALIDATION_GATE_BLOCKED")
    canonical=json.dumps(record,sort_keys=True,separators=(",",":"),allow_nan=False)
    return ResearchFeedback(record["symbol"],record["timeframe"],record["strategy_id"],record["regime"],digest.lower(),record["window_id"],record["sample_count"],float(record["profit_factor"]),float(record["expectancy_r"]),float(record["max_drawdown_r"]),sha256(canonical.encode()).hexdigest())
