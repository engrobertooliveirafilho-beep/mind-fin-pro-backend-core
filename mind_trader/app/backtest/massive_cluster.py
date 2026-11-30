import json, time
from pathlib import Path
from mind_trader.app.backtest.market_core import backtest_sma_cross, load_ohlcv, metrics, capture_research_snapshot
from mind_trader.app.validation.edge_validation import validate_backtest_trades
from mind_trader.app.genomes.strategy_genome import validate_genome
from mind_trader.app.data.dataset_lineage_gate import require_dataset_with_lineage

def _execute_causal_long(
    rows,signals,symbol,timeframe,strategy,params,
    initial_capital,cost_per_trade,
    contract_multiplier,spread_points,slippage_points
):
    import math

    values=(
        initial_capital,cost_per_trade,
        contract_multiplier,spread_points,
        slippage_points
    )

    if any(
        type(v) not in (int,float)
        or not math.isfinite(v)
        for v in values
    ):
        raise ValueError("INVALID_FINANCIAL_PARAMETERS")

    if (
        initial_capital<=0
        or contract_multiplier<=0
        or min(
            cost_per_trade,spread_points,
            slippage_points
        )<0
    ):
        raise ValueError("INVALID_FINANCIAL_PARAMETERS")

    cash=float(initial_capital)
    equity=[cash]
    trades=[]
    entry=None
    pending=None
    adjustment=spread_points/2+slippage_points

    previous_ts=None

    for i,bar in enumerate(rows):
        ts=bar["ts"]
        opening=float(bar["open"])
        closing=float(bar["close"])

        if (
            not math.isfinite(opening)
            or not math.isfinite(closing)
            or not isinstance(ts,str)
            or not ts.strip()
            or (
                previous_ts is not None
                and ts<=previous_ts
            )
        ):
            raise ValueError("INVALID_EXECUTION_BAR")

        previous_ts=ts

        if pending is not None:
            action,signal_index,signal_ts=pending

            if signal_index!=i-1:
                raise RuntimeError("NONCAUSAL_EXECUTION")

            if action=="BUY" and entry is None:
                fill=opening+adjustment
                cash-=cost_per_trade

                entry={
                    "price":fill,
                    "signal_ts":signal_ts,
                    "fill_ts":ts,
                    "fill_index":i
                }

            elif action=="SELL" and entry is not None:
                fill=opening-adjustment

                gross=(
                    fill-entry["price"]
                )*contract_multiplier

                commission=2*cost_per_trade
                net=gross-commission

                cash+=gross-cost_per_trade

                trades.append({
                    "entry":entry["price"],
                    "exit":fill,
                    "entry_signal_ts":entry["signal_ts"],
                    "entry_ts":entry["fill_ts"],
                    "entry_index":entry["fill_index"],
                    "exit_signal_ts":signal_ts,
                    "exit_ts":ts,
                    "exit_index":i,
                    "ts":ts,
                    "gross_pnl":gross,
                    "commission":commission,
                    "pnl":net
                })

                entry=None

            pending=None

        marked=cash

        if entry is not None:
            marked+=(
                closing-adjustment-entry["price"]
            )*contract_multiplier-cost_per_trade

        equity.append(marked)

        buy,sell=signals(i)

        if buy and entry is None:
            pending=("BUY",i,ts)

        elif sell and entry is not None:
            pending=("SELL",i,ts)

    realized=sum(t["pnl"] for t in trades)
    open_commission=cost_per_trade if entry else 0.0

    if not math.isclose(
        cash,
        initial_capital+realized-open_commission,
        rel_tol=1e-10,abs_tol=1e-8
    ):
        raise RuntimeError("CASH_RECONCILIATION_FAILED")

    return {
        "symbol":symbol,
        "timeframe":timeframe,
        "strategy":strategy,
        "params":{
            **params,
            "cost_per_trade":cost_per_trade,
            "contract_multiplier":contract_multiplier,
            "spread_points":spread_points,
            "slippage_points":slippage_points
        },
        "metrics":metrics(equity,trades),
        "trades":trades,
        "equity":equity,
        "financial_reconciliation":{
            "initial_capital":initial_capital,
            "final_cash":cash,
            "final_equity":equity[-1],
            "realized_net_profit":realized,
            "open_position":entry is not None,
            "open_entry_commission":open_commission,
            "pending_signal_unfilled":pending is not None,
            "cash_reconciled":True
        },
        "execution_model":"NEXT_BAR_OPEN",
        "price_reference":"ASSUMED_MID",
        "financial_model":"PARAMETERIZED_RESEARCH_ONLY",
        "broker_costs_verified":False,
        "swap_model_verified":False,
        "currency_conversion_verified":False,
        "scientific_edge_certified":False,
        "promotion_allowed":False,
        "production":"BLOCKED",
        "edge_claim":"NONE",
        "decision":"RESEARCH_ONLY_NOT_PROMOTED"
    }


def backtest_breakout(
    symbol,timeframe,lookback=20,buffer=0.0,
    initial_capital=100000,cost_per_trade=1.0,
    db_path="mind_trader/data/market.sqlite",
    *,contract_multiplier=1.0,
    spread_points=0.0,slippage_points=0.0
):
    import math

    if type(lookback) is not int or lookback<1:
        raise ValueError("INVALID_LOOKBACK")

    if (
        type(buffer) not in (int,float)
        or not math.isfinite(buffer)
        or buffer<0
    ):
        raise ValueError("INVALID_BUFFER")

    rows=load_ohlcv(symbol,timeframe,db_path)

    if len(rows)<lookback+10:
        raise ValueError("DADOS_INSUFICIENTES_REAIS")

    def signals(i):
        if i<lookback:
            return False,False

        previous=rows[i-lookback:i]

        high=max(float(r["high"]) for r in previous)
        low=min(float(r["low"]) for r in previous)
        price=float(rows[i]["close"])

        return price>high+buffer,price<low

    return _execute_causal_long(
        rows,signals,symbol,timeframe,"BREAKOUT",
        {"lookback":lookback,"buffer":buffer},
        initial_capital,cost_per_trade,
        contract_multiplier,spread_points,
        slippage_points
    )

def backtest_pullback(
    symbol,timeframe,ema=20,pullback_depth=0.5,
    initial_capital=100000,cost_per_trade=1.0,
    db_path="mind_trader/data/market.sqlite",
    *,contract_multiplier=1.0,
    spread_points=0.0,slippage_points=0.0
):
    import math

    if type(ema) is not int or ema<1:
        raise ValueError("INVALID_EMA")

    if (
        type(pullback_depth) not in (int,float)
        or not math.isfinite(pullback_depth)
        or pullback_depth<0
    ):
        raise ValueError("INVALID_PULLBACK_DEPTH")

    rows=load_ohlcv(symbol,timeframe,db_path)

    if len(rows)<ema+10:
        raise ValueError("DADOS_INSUFICIENTES_REAIS")

    closes=[float(r["close"]) for r in rows]
    alpha=2/(ema+1)
    e=[]
    cur=closes[0]

    for c in closes:
        cur=alpha*c+(1-alpha)*cur
        e.append(cur)

    def signals(i):
        if i<ema:
            return False,False

        price=closes[i]
        trend=e[i]>e[i-5] if i>=5 else False
        dip=(e[i]-price)/e[i] if e[i] else 0

        return (
            trend and dip>pullback_depth/100,
            price>e[i] or not trend
        )

    return _execute_causal_long(
        rows,signals,symbol,timeframe,"PULLBACK",
        {"ema":ema,"pullback_depth":pullback_depth},
        initial_capital,cost_per_trade,
        contract_multiplier,spread_points,
        slippage_points
    )

def synthetic_trades_from_backtest(report):
    trades = report.get("trades")

    if not isinstance(trades, list):
        raise ValueError("BLOCKED_MISSING_OBSERVED_TRADES")

    return trades

def run_genome_backtest(genome, db_path="mind_trader/data/market.sqlite", dataset_id=None, catalog_path="mind_trader/reports/P8.61_data_catalog.json", lineage_path="mind_trader/reports/P8.64_dataset_lineage.json"):
    if not isinstance(dataset_id, str) or not dataset_id.strip():
        return {
            "genome_id": genome.get("genome_id"),
            "status": "BLOCKED_DATASET_LINEAGE",
            "reason": "DATASET_ID_REQUIRED",
            "production": "BLOCKED",
            "edge_claim": "NONE"
        }

    if dataset_id:
        ds=require_dataset_with_lineage(
            dataset_id,
            catalog_path,
            lineage_path,
            expected_symbol=genome.get("symbol"),
            expected_timeframe=genome.get("timeframe"),
            expected_db_path=db_path
        )
        if not ds["allowed"]:
            return {"genome_id":genome.get("genome_id"),"status":"BLOCKED_DATASET_LINEAGE","dataset_lineage_check":ds,"production":"BLOCKED","edge_claim":"NONE"}

    ok,reason=validate_genome(genome)
    if not ok:
        return {"genome_id":genome.get("genome_id"),"status":"BLOCKED","reason":reason,"production":"BLOCKED","edge_claim":"NONE"}

    p=genome["params"]
    try:
        snapshot=capture_research_snapshot(
            db_path,
            ds["database_sha256"],
            dataset_id,
            genome["symbol"],
            genome["timeframe"]
        )

        capture_check=require_dataset_with_lineage(
            dataset_id,catalog_path,lineage_path,
            expected_symbol=genome["symbol"],
            expected_timeframe=genome["timeframe"],
            expected_db_path=db_path
        )

        if (
            not capture_check["allowed"]
            or capture_check.get("database_sha256")!=snapshot.sha256
        ):
            return {
                "genome_id":genome.get("genome_id"),
                "status":"BLOCKED_DATASET_LINEAGE",
                "reason":"SNAPSHOT_AUTHORITY_CHANGED",
                "production":"BLOCKED",
                "edge_claim":"NONE"
            }

        if genome["strategy_type"]=="SMA_CROSS":
            bt=backtest_sma_cross(genome["symbol"],genome["timeframe"],fast=p["fast"],slow=p["slow"],db_path=snapshot)
        elif genome["strategy_type"]=="BREAKOUT":
            bt=backtest_breakout(genome["symbol"],genome["timeframe"],lookback=p["lookback"],buffer=p["buffer"],db_path=snapshot)
        elif genome["strategy_type"]=="PULLBACK":
            bt=backtest_pullback(genome["symbol"],genome["timeframe"],ema=p["ema"],pullback_depth=p["pullback_depth"],db_path=snapshot)
        else:
            return {"genome_id":genome["genome_id"],"status":"SKIPPED_UNSUPPORTED_STRATEGY","production":"BLOCKED","edge_claim":"NONE"}

        postcheck = require_dataset_with_lineage(
            dataset_id,
            catalog_path,
            lineage_path,
            expected_symbol=genome["symbol"],
            expected_timeframe=genome["timeframe"],
            expected_db_path=db_path
        )

        if (
            not postcheck["allowed"]
            or postcheck.get("database_sha256") != ds.get("database_sha256")
        ):
            return {
                "genome_id": genome.get("genome_id"),
                "status": "BLOCKED_DATASET_LINEAGE",
                "reason": "DATA_CHAIN_CHANGED_DURING_BACKTEST",
                "production": "BLOCKED",
                "edge_claim": "NONE"
            }

        validation=validate_backtest_trades(synthetic_trades_from_backtest(bt))
        return {"genome_id":genome["genome_id"],"status":"TESTED","dataset_id":dataset_id,
                "snapshot":{
                    "sha256":snapshot.sha256,
                    "dataset_id":snapshot.dataset_id,
                    "symbol":snapshot.symbol,
                    "timeframe":snapshot.timeframe,
                    "isolated_in_memory":True,
                    "provenance_certified":False
                },"backtest":bt,"validation":validation,"production":"BLOCKED","edge_claim":"NONE"}
    except Exception as e:
        return {"genome_id":genome["genome_id"],"status":"FAILED","reason":str(e),"production":"BLOCKED","edge_claim":"NONE"}

def massive_backtest_cluster(genomes, db_path="mind_trader/data/market.sqlite", limit=None, dataset_id=None, catalog_path="mind_trader/reports/P8.61_data_catalog.json", lineage_path="mind_trader/reports/P8.64_dataset_lineage.json"):
    started=time.time(); selected=genomes[:limit] if limit else genomes
    results=[run_genome_backtest(g,db_path,dataset_id,catalog_path,lineage_path) for g in selected]
    ranked=sorted(results,key=lambda r: float(r.get("backtest",{}).get("metrics",{}).get("expectancy",0)),reverse=True)
    return {"requested":len(genomes),"executed":len(selected),"tested":sum(1 for r in results if r["status"]=="TESTED"),"failed":sum(1 for r in results if r["status"]=="FAILED"),"skipped":sum(1 for r in results if r["status"].startswith("SKIPPED")),"blocked":sum(1 for r in results if r["status"].startswith("BLOCKED")),"elapsed_sec":round(time.time()-started,6),"ranking":ranked,"decision":"RESEARCH_ONLY","production":"BLOCKED","edge_claim":"NONE"}

def save_cluster_report(report,path="mind_trader/reports/P8.37_massive_backtest_cluster.json"):
    Path(path).parent.mkdir(parents=True,exist_ok=True)
    Path(path).write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
    return path
