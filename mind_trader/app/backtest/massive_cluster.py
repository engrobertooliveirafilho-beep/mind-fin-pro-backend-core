import json, time
from pathlib import Path
from mind_trader.app.backtest.market_core import backtest_sma_cross, load_ohlcv, metrics, capture_research_snapshot
from mind_trader.app.validation.edge_validation import validate_backtest_trades
from mind_trader.app.genomes.strategy_genome import validate_genome
from mind_trader.app.data.dataset_lineage_gate import require_dataset_with_lineage

def _execute_causal_long(
    rows,signals,symbol,timeframe,strategy,params,
    initial_capital,cost_per_trade,
    contract_multiplier,spread_points,slippage_points,
    price_reference="ASSUMED_MID",
    pnl_converter=None,
    spread_provider=None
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

    if pnl_converter is not None and not callable(pnl_converter):
        raise ValueError("INVALID_PNL_CONVERTER")

    def account_pnl(amount, timestamp, phase):
        if pnl_converter is None:
            result=amount
        else:
            result=pnl_converter(amount,timestamp,phase)

        if (
            type(result) not in (int,float)
            or not math.isfinite(result)
        ):
            raise ValueError("INVALID_CONVERTED_PNL")

        if amount==0 and result!=0:
            raise ValueError("ZERO_PNL_CONVERSION_MISMATCH")

        if amount!=0 and (
            result==0 or (amount>0)!=(result>0)
        ):
            raise ValueError("PNL_CONVERSION_SIGN_MISMATCH")

        return result

    cash=float(initial_capital)
    equity=[cash]
    trades=[]
    entry=None
    pending=None
    if price_reference not in (
        "ASSUMED_MID","BID"
    ):
        raise ValueError("INVALID_PRICE_REFERENCE")

    from mind_trader.app.backtest.causal_financial_authority import resolve_execution_spread

    if spread_provider is not None:
        if not callable(spread_provider):
            raise ValueError("INVALID_SPREAD_PROVIDER")
        if spread_points != 0:
            raise ValueError("AMBIGUOUS_SPREAD_SCENARIO")

    def spread_at(timestamp, phase, buying):
        # Long BID: venda e liquidacao usam BID.
        if price_reference == "BID" and not buying:
            return 0.0

        value = resolve_execution_spread(
            spread_points, spread_provider,
            timestamp, phase
        )

        return (
            value if price_reference == "BID"
            else value / 2
        )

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
                fill=opening+spread_at(ts,"ENTRY_OPEN",True)+slippage_points
                cash-=cost_per_trade

                entry={
                    "price":fill,
                    "signal_ts":signal_ts,
                    "fill_ts":ts,
                    "fill_index":i
                }

            elif action=="SELL" and entry is not None:
                fill=opening-spread_at(ts,"EXIT_OPEN",False)-slippage_points

                gross=(
                    fill-entry["price"]
                )*contract_multiplier

                gross_native=gross
                gross=account_pnl(
                    gross_native,ts,"EXIT_OPEN"
                )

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
                    "gross_pnl_native":gross_native,
                    "pnl_conversion_applied":pnl_converter is not None,
                    "commission":commission,
                    "pnl":net
                })

                entry=None

            pending=None

        marked=cash

        if entry is not None:
            floating_native=(
                closing-spread_at(ts,"BAR_CLOSE",False)-slippage_points-entry["price"]
            )*contract_multiplier

            floating_account=account_pnl(
                floating_native,ts,"BAR_CLOSE"
            )

            marked+=floating_account-cost_per_trade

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
        "price_reference":price_reference,
        "spread_model":(
            "DYNAMIC_RESEARCH_SCENARIO"
            if spread_provider is not None
            else "CONSTANT_RESEARCH_SCENARIO"
        ),
        "financial_model":(
            "FX_PARAMETERIZED_RESEARCH_ONLY"
            if pnl_converter is not None
            else "PARAMETERIZED_RESEARCH_ONLY"
        ),
        "pnl_conversion_applied":pnl_converter is not None,
        "historical_conversion_certified":False,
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
    spread_points=0.0,slippage_points=0.0,
    price_reference="ASSUMED_MID",
    pnl_converter=None,
    spread_provider=None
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
        slippage_points,price_reference,
        pnl_converter=pnl_converter,
        spread_provider=spread_provider
    )

def backtest_pullback(
    symbol,timeframe,ema=20,pullback_depth=0.5,
    initial_capital=100000,cost_per_trade=1.0,
    db_path="mind_trader/data/market.sqlite",
    *,contract_multiplier=1.0,
    spread_points=0.0,slippage_points=0.0,
    price_reference="ASSUMED_MID",
    pnl_converter=None,
    spread_provider=None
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
        slippage_points,price_reference,
        pnl_converter=pnl_converter,
        spread_provider=spread_provider
    )

def synthetic_trades_from_backtest(report):
    trades = report.get("trades")

    if not isinstance(trades, list):
        raise ValueError("BLOCKED_MISSING_OBSERVED_TRADES")

    return trades

def resolve_financial_authority(
    path,expected_sha256,*,symbol,timeframe,
    source_sha256,volume,commission,slippage,
    fx_authority_path=None,
    fx_authority_sha256=None,
    spread_authority_path=None,
    spread_authority_sha256=None,
    assumed_fx_ask_spread=None
):
    import hashlib
    import json
    import math
    from pathlib import Path
    from decimal import Decimal

    raw=Path(path).read_bytes()

    if hashlib.sha256(raw).hexdigest()!=expected_sha256:
        raise ValueError("FINANCIAL_AUTHORITY_HASH_MISMATCH")

    a=json.loads(raw)

    if (
        a.get("schema")!="P11_FINANCIAL_AUTHORITY_CANDIDATE_V1"
        or a.get("paper_only") is not True
        or a.get("promotion_allowed") is not False
        or a.get("historical_costs_verified") is not False
    ):
        raise ValueError("INVALID_FINANCIAL_AUTHORITY")

    matches=[
        r for r in a["instruments"]
        if r["symbol"]==symbol
    ]

    if len(matches)!=1:
        raise ValueError("INSTRUMENT_NOT_UNIQUE")

    r=matches[0]

    if (
        r.get("current_metadata_verified") is not True
        or r.get("historical_costs_verified") is not False
        or r.get("promotion_allowed") is not False
    ):
        raise ValueError("INVALID_INSTRUMENT_AUTHORITY")

    links=[
        x for x in r["dataset_links"]
        if x["timeframe"]==timeframe
        and x["source_sha256"]==source_sha256
    ]

    if len(links)!=1:
        raise ValueError("FINANCIAL_DATASET_IDENTITY_MISMATCH")

    if r["chart_price_reference"]!="BID":
        raise ValueError("UNSUPPORTED_PRICE_REFERENCE")

    if (
        not r.get("profit_currency")
        or r.get("account_currency")!="USD"
    ):
        raise ValueError("INVALID_ACCOUNT_CURRENCY")

    fx_args=(
        fx_authority_path,
        fx_authority_sha256,
        assumed_fx_ask_spread
    )

    needs_fx=r["profit_currency"]!="USD"

    if needs_fx and any(x is None for x in fx_args):
        raise ValueError("VERIFIED_CURRENCY_CONVERSION_REQUIRED")

    if not needs_fx and any(x is not None for x in fx_args):
        raise ValueError("UNEXPECTED_FX_AUTHORITY")

    converter=None
    fx_events=[]

    if needs_fx:
        from mind_trader.app.backtest.causal_financial_authority import sealed_bytes

        fx_document=json.loads(
            sealed_bytes(
                fx_authority_path,
                fx_authority_sha256
            )
        )

        if fx_document.get("financial_authority_sha256")!=expected_sha256:
            raise ValueError("FX_FINANCIAL_AUTHORITY_MISMATCH")

        fx_links=[
            link for link in fx_document["links"]
            if link["symbol"]==symbol
            and link["timeframe"]==timeframe
            and link["target_source_sha256"]==source_sha256
        ]

        if (
            len(fx_links)!=1
            or fx_links[0]["profit_currency"]!=r["profit_currency"]
        ):
            raise ValueError("FX_PROFIT_CURRENCY_MISMATCH")

        converter,fx_events=bind_sealed_fx_converter(
            fx_authority_path,
            fx_authority_sha256,
            symbol=symbol,
            timeframe=timeframe,
            source_sha256=source_sha256,
            assumed_ask_spread=assumed_fx_ask_spread
        )

    values=(
        volume,commission,slippage,
        r["volume_min"],r["volume_max"],
        r["volume_step"],r["contract_size"],
        r["spread_price_current"]
    )

    if any(
        type(v) not in (int,float)
        or not math.isfinite(v)
        for v in values
    ):
        raise ValueError("INVALID_FINANCIAL_VALUES")

    if (
        min(volume,r["volume_min"],r["volume_step"],
            r["contract_size"])<=0
        or min(commission,slippage,
               r["spread_price_current"])<0
        or not r["volume_min"]<=volume<=r["volume_max"]
    ):
        raise ValueError("INVALID_FINANCIAL_RANGE")

    v=Decimal(str(volume))
    step=Decimal(str(r["volume_step"]))
    minimum=Decimal(str(r["volume_min"]))

    if (v-minimum)%step!=0:
        raise ValueError("INVALID_VOLUME_STEP")

    multiplier=r["contract_size"]*volume

    if not math.isfinite(multiplier):
        raise ValueError("INVALID_CONTRACT_MULTIPLIER")

    spread_provider=None
    spread_events=[]

    spread_args=(
        spread_authority_path,
        spread_authority_sha256
    )

    dynamic_spread=any(
        x is not None for x in spread_args
    )

    if dynamic_spread:
        if any(x is None for x in spread_args):
            raise ValueError(
                "INCOMPLETE_SPREAD_AUTHORITY"
            )

        from mind_trader.app.backtest.causal_financial_authority import bind_sealed_spread_provider

        spread_provider,spread_events=bind_sealed_spread_provider(
            spread_authority_path,
            spread_authority_sha256,
            symbol=symbol,
            timeframe=timeframe,
            source_sha256=source_sha256,
            point=r["point"]
        )

    return {
        "execution_kwargs":{
            "contract_multiplier":multiplier,
            "spread_points":0.0 if dynamic_spread else r["spread_price_current"],
            "slippage_points":slippage,
            "cost_per_trade":commission,
            "price_reference":"BID",
            **({"spread_provider":spread_provider}
               if dynamic_spread else {}),
            **(
                {"pnl_converter":converter}
                if converter is not None else {}
            )
        },
        "symbol":symbol,
        "timeframe":timeframe,
        "source_sha256":source_sha256,
        "authority_sha256":expected_sha256,
        "broker_symbol":r["broker_symbol"],
        "server":r["server"],
        "volume_lots":volume,
        "account_currency":r["account_currency"],
        "cost_basis":(
            "PRIOR_BAR_SPREAD_AND_FX_SCENARIO"
            if dynamic_spread and needs_fx
            else "PRIOR_BAR_SPREAD_SCENARIO"
            if dynamic_spread else
            "CURRENT_SPREAD_AND_FX_SCENARIO"
            if needs_fx else "CURRENT_SPREAD_SCENARIO"
        ),
        "fx_scenario_enabled":needs_fx,
        "fx_authority_sha256":fx_authority_sha256,
        "fx_events":fx_events,
        "dynamic_spread_enabled":dynamic_spread,
        "spread_authority_sha256":spread_authority_sha256,
        "spread_events":spread_events,
        "instrument_spread_basis":(
            "PRIOR_BAR_SPREAD_SCENARIO"
            if dynamic_spread else "CURRENT_SPREAD_SCENARIO"
        ),
        "historical_conversion_certified":False,
        "historical_costs_verified":False,
        "commission_verified":False,
        "slippage_verified":False,
        "swap_model_verified":False,
        "promotion_allowed":False,
        "scientific_edge_certified":False
    }


def run_genome_backtest(genome, db_path="mind_trader/data/market.sqlite", dataset_id=None, catalog_path="mind_trader/reports/P8.61_data_catalog.json", lineage_path="mind_trader/reports/P8.64_dataset_lineage.json", *, financial_authority_path=None, financial_authority_sha256=None, volume_lots=None, commission=None, slippage=None,
    fx_authority_path=None,
    fx_authority_sha256=None,
    spread_authority_path=None,
    spread_authority_sha256=None,
    assumed_fx_ask_spread=None):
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

        financial=None
        execution_kwargs={}

        supplied=(
            financial_authority_path,
            financial_authority_sha256,
            volume_lots,commission,slippage
        )

        fx_supplied=(
            fx_authority_path,
            fx_authority_sha256,
            assumed_fx_ask_spread
        )

        if (
            any(x is not None for x in (
                *fx_supplied,
                spread_authority_path,
                spread_authority_sha256
            ))
            and any(x is None for x in supplied)
        ):
            return {
                "genome_id":genome.get("genome_id"),
                "status":"BLOCKED_FINANCIAL_AUTHORITY",
                "reason":"INCOMPLETE_BASE_FINANCIAL_AUTHORITY",
                "production":"BLOCKED",
                "edge_claim":"NONE",
                "promotion_allowed":False
            }

        if any(x is not None for x in supplied):
            try:
                if any(x is None for x in supplied):
                    raise ValueError("INCOMPLETE_FINANCIAL_AUTHORITY")

                import json
                from pathlib import Path

                catalog=json.loads(
                    Path(catalog_path).read_text(
                        encoding="utf-8-sig"
                    )
                )

                if isinstance(catalog,dict):
                    catalog=catalog["datasets"]

                matches=[
                    r for r in catalog
                    if r.get("dataset_id")==dataset_id
                ]

                if len(matches)!=1:
                    raise ValueError("DATASET_NOT_UNIQUE")

                record=matches[0]

                if (
                    record.get("symbol")!=genome["symbol"]
                    or record.get("timeframe")!=genome["timeframe"]
                ):
                    raise ValueError("DATASET_IDENTITY_MISMATCH")

                financial=resolve_financial_authority(
                    financial_authority_path,
                    financial_authority_sha256,
                    symbol=genome["symbol"],
                    timeframe=genome["timeframe"],
                    source_sha256=record["source_hash"],
                    volume=volume_lots,
                    commission=commission,
                    slippage=slippage,
                    fx_authority_path=fx_authority_path,
                    fx_authority_sha256=fx_authority_sha256,
                    spread_authority_path=spread_authority_path,
                    spread_authority_sha256=spread_authority_sha256,
                    assumed_fx_ask_spread=assumed_fx_ask_spread
                )

                execution_kwargs=financial["execution_kwargs"]

            except Exception as exc:
                return {
                    "genome_id":genome.get("genome_id"),
                    "status":"BLOCKED_FINANCIAL_AUTHORITY",
                    "reason":str(exc),
                    "production":"BLOCKED",
                    "edge_claim":"NONE",
                    "promotion_allowed":False
                }

        if genome["strategy_type"]=="SMA_CROSS":
            bt=backtest_sma_cross(genome["symbol"],genome["timeframe"],fast=p["fast"],slow=p["slow"],db_path=snapshot,**execution_kwargs)
        elif genome["strategy_type"]=="BREAKOUT":
            bt=backtest_breakout(genome["symbol"],genome["timeframe"],lookback=p["lookback"],buffer=p["buffer"],db_path=snapshot,**execution_kwargs)
        elif genome["strategy_type"]=="PULLBACK":
            bt=backtest_pullback(genome["symbol"],genome["timeframe"],ema=p["ema"],pullback_depth=p["pullback_depth"],db_path=snapshot,**execution_kwargs)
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

        if financial is not None:
            bt["financial_authority"]={
                k:v for k,v in financial.items()
                if k!="execution_kwargs"
            }

            bt["financial_authority"]["execution_kwargs"]={
                k:v for k,v in execution_kwargs.items()
                if k not in ("pnl_converter","spread_provider")
            }
            bt["financial_model"]=(
                "FX_PRIOR_BAR_SPREAD_SCENARIO_ONLY"
                if financial.get("dynamic_spread_enabled")
                and financial.get("fx_scenario_enabled")
                else "PRIOR_BAR_SPREAD_SCENARIO_ONLY"
                if financial.get("dynamic_spread_enabled")
                else "FX_CURRENT_COST_SCENARIO_ONLY"
                if financial.get("fx_scenario_enabled")
                else "CURRENT_COST_SCENARIO_ONLY"
            )

        bt["promotion_allowed"]=False
        bt["scientific_edge_certified"]=False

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
    except ValueError as e:
        if str(e) in (
            "SPREAD_QUOTE_UNAVAILABLE",
            "FX_QUOTE_UNAVAILABLE",
            "STALE_FX_QUOTE",
            "NONCAUSAL_FX_QUOTE"
        ):
            return {
                "genome_id":genome.get("genome_id"),
                "status":"BLOCKED_FINANCIAL_AUTHORITY",
                "reason":str(e),
                "production":"BLOCKED",
                "edge_claim":"NONE",
                "promotion_allowed":False
            }
        return {
            "genome_id":genome.get("genome_id"),
            "status":"FAILED",
            "reason":str(e),
            "production":"BLOCKED",
            "edge_claim":"NONE"
        }
    except Exception as e:
        return {"genome_id":genome["genome_id"],"status":"FAILED","reason":str(e),"production":"BLOCKED","edge_claim":"NONE"}

def massive_backtest_cluster(genomes, db_path="mind_trader/data/market.sqlite", limit=None, dataset_id=None, catalog_path="mind_trader/reports/P8.61_data_catalog.json", lineage_path="mind_trader/reports/P8.64_dataset_lineage.json", *, financial_authority_path=None, financial_authority_sha256=None, volume_lots=None, commission=None, slippage=None,
    fx_authority_path=None,
    fx_authority_sha256=None,
    spread_authority_path=None,
    spread_authority_sha256=None,
    assumed_fx_ask_spread=None):
    started=time.time(); selected=genomes[:limit] if limit else genomes
    results=[run_genome_backtest(
            g,db_path,dataset_id,catalog_path,lineage_path,
            financial_authority_path=financial_authority_path,
            financial_authority_sha256=financial_authority_sha256,
            volume_lots=volume_lots,
            commission=commission,
            slippage=slippage,
            fx_authority_path=fx_authority_path,
            fx_authority_sha256=fx_authority_sha256,
            spread_authority_path=spread_authority_path,
            spread_authority_sha256=spread_authority_sha256,
            assumed_fx_ask_spread=assumed_fx_ask_spread
        ) for g in selected]
    ranked=sorted(results,key=lambda r: float(r.get("backtest",{}).get("metrics",{}).get("expectancy",0)),reverse=True)
    return {"requested":len(genomes),"executed":len(selected),"tested":sum(1 for r in results if r["status"]=="TESTED"),"failed":sum(1 for r in results if r["status"]=="FAILED"),"skipped":sum(1 for r in results if r["status"].startswith("SKIPPED")),"blocked":sum(1 for r in results if r["status"].startswith("BLOCKED")),"elapsed_sec":round(time.time()-started,6),"ranking":ranked,"decision":"RESEARCH_ONLY","production":"BLOCKED","edge_claim":"NONE"}

def save_cluster_report(report,path="mind_trader/reports/P8.37_massive_backtest_cluster.json"):
    Path(path).parent.mkdir(parents=True,exist_ok=True)
    Path(path).write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
    return path

def bind_sealed_fx_converter(
    path, expected_sha256, *,
    symbol, timeframe, source_sha256,
    assumed_ask_spread
):
    from datetime import datetime, timezone
    from mind_trader.app.backtest.causal_financial_authority import (
        load_fx_candidates,
        convert_candidate_scenario,
        finite
    )

    spread=finite(assumed_ask_spread)

    if spread<0:
        raise ValueError("INVALID_ASSUMED_FX_SPREAD")

    authority=load_fx_candidates(
        path,expected_sha256,
        symbol=symbol,
        timeframe=timeframe,
        source_sha256=source_sha256
    )

    events=[]

    def convert(amount,timestamp,phase):
        if phase not in ("EXIT_OPEN","BAR_CLOSE"):
            raise ValueError("INVALID_FX_EVENT_PHASE")

        if not isinstance(timestamp,str):
            raise ValueError("INVALID_FX_TIMESTAMP")

        dt=datetime.fromisoformat(
            timestamp.replace("Z","+00:00")
        )

        if dt.tzinfo is None:
            dt=dt.replace(tzinfo=timezone.utc)

        if dt.microsecond:
            raise ValueError("INVALID_FX_TIMESTAMP_PRECISION")

        epoch=int(dt.timestamp())

        result=convert_candidate_scenario(
            authority,epoch,amount,
            assumed_ask_spread=spread
        )

        events.append({
            "phase":phase,
            "bar_open_epoch":epoch,
            "quote_epoch":result["quote_epoch"],
            "native_pnl":amount,
            "account_pnl_usd":result["pnl_usd"],
            "bid":result["bid"],
            "assumed_ask":result["assumed_ask"],
            "observed_ask":result["observed_ask"],
            "effective_ask":result["effective_ask"],
            "quote_epoch_ms":result["quote_epoch_ms"],
            "quote_basis":result["quote_basis"],
            "cost_basis":result["cost_basis"],
            "valuation_basis":"BAR_OPEN_ANCHORED_FX_SCENARIO",
            "historical_conversion_certified":False
        })

        return result["pnl_usd"]

    return convert,events
