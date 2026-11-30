import csv, sqlite3, json, math, statistics, tempfile
from pathlib import Path
from datetime import datetime, UTC

SCHEMA = """
CREATE TABLE IF NOT EXISTS ohlcv (
 id INTEGER PRIMARY KEY AUTOINCREMENT,
 symbol TEXT NOT NULL,
 timeframe TEXT NOT NULL,
 ts TEXT NOT NULL,
 open REAL NOT NULL,
 high REAL NOT NULL,
 low REAL NOT NULL,
 close REAL NOT NULL,
 volume REAL NOT NULL,
 source_file TEXT NOT NULL,
 ingested_at TEXT NOT NULL,
 UNIQUE(symbol,timeframe,ts)
);
CREATE TABLE IF NOT EXISTS backtest_runs (
 id TEXT PRIMARY KEY,
 symbol TEXT,
 timeframe TEXT,
 strategy TEXT,
 params_json TEXT,
 started_at TEXT,
 report_json TEXT,
 decision TEXT
);
"""

def db(path="mind_trader/data/market.sqlite"):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    con=sqlite3.connect(path)
    con.executescript(SCHEMA)
    return con

def read_canonical_ohlcv(csv_path):
    rows = []
    seen = set()
    previous = None

    with Path(csv_path).open(
        "r", encoding="utf-8-sig", newline=""
    ) as f:
        reader = csv.DictReader(f)
        fields = ("ts","open","high","low","close","volume")

        if not set(fields).issubset(reader.fieldnames or []):
            raise ValueError("INVALID_OHLCV_SCHEMA")

        for x in reader:
            ts = x["ts"].strip()
            values = tuple(float(x[k]) for k in fields[1:])

            if not ts or ts in seen:
                raise ValueError("INVALID_OR_DUPLICATE_TIMESTAMP")

            if previous is not None and ts <= previous:
                raise ValueError("INVALID_TIMESTAMP_ORDER")

            if not all(math.isfinite(v) for v in values):
                raise ValueError("NONFINITE_OHLCV")

            o,h,l,c,v = values

            if h < max(o,c) or l > min(o,c) or h < l or v < 0:
                raise ValueError("INVALID_OHLCV_VALUES")

            rows.append((ts,*values))
            seen.add(ts)
            previous = ts

    if not rows:
        raise ValueError("EMPTY_DATASET")

    return rows


def ingest_ohlcv_csv(csv_path, symbol, timeframe, db_path="mind_trader/data/market.sqlite"):
    from contextlib import closing

    p = Path(csv_path).resolve(strict=True)
    rows = read_canonical_ohlcv(p)

    with closing(db(db_path)) as con:
        with con:
            for row in rows:
                existing = con.execute(
                    """SELECT ts,open,high,low,close,volume
                       FROM ohlcv
                       WHERE symbol=? AND timeframe=? AND ts=?""",
                    (symbol,timeframe,row[0])
                ).fetchone()

                if existing is not None:
                    if tuple(existing) != row:
                        raise ValueError("CONFLICTING_EXISTING_BAR")
                    continue

                con.execute(
                    """INSERT INTO ohlcv(
                       symbol,timeframe,ts,open,high,low,close,
                       volume,source_file,ingested_at
                       ) VALUES(?,?,?,?,?,?,?,?,?,?)""",
                    (symbol,timeframe,*row,str(p),
                     datetime.now(UTC).isoformat())
                )

            actual = con.execute(
                """SELECT ts,open,high,low,close,volume
                   FROM ohlcv WHERE symbol=? AND timeframe=?
                   ORDER BY ts""",
                (symbol,timeframe)
            ).fetchall()

            if actual != rows:
                raise ValueError("CSV_SQLITE_CONTENT_MISMATCH")

    return {
        "ingested_rows_seen":len(rows),
        "db_path":db_path,
        "symbol":symbol,
        "timeframe":timeframe,
        "semantic_integrity_verified":True
    }


from dataclasses import dataclass
from contextlib import closing
import hashlib


@dataclass(frozen=True, slots=True)
class ResearchSnapshot:
    payload: bytes
    sha256: str
    dataset_id: str
    symbol: str
    timeframe: str

    def __post_init__(self):
        if type(self.payload) is not bytes:
            raise ValueError("SNAPSHOT_PAYLOAD_NOT_IMMUTABLE")

        if hashlib.sha256(self.payload).hexdigest()!=self.sha256:
            raise ValueError("SNAPSHOT_HASH_MISMATCH")

        if not all(
            isinstance(x,str) and x.strip()
            for x in (self.dataset_id,self.symbol,self.timeframe)
        ):
            raise ValueError("SNAPSHOT_IDENTITY_MISSING")


def capture_research_snapshot(
    db_path, expected_sha256, dataset_id, symbol, timeframe
):
    from mind_trader.app.data.dataset_lineage import database_identity

    p=Path(db_path).resolve(strict=True)

    before=database_identity(p)

    if before["sha256"]!=expected_sha256:
        raise ValueError("SNAPSHOT_SOURCE_HASH_MISMATCH")

    payload=p.read_bytes()

    if hashlib.sha256(payload).hexdigest()!=expected_sha256:
        raise ValueError("SNAPSHOT_CAPTURE_HASH_MISMATCH")

    after=database_identity(p)

    if after["sha256"]!=expected_sha256:
        raise ValueError("SNAPSHOT_SOURCE_CHANGED")

    snapshot=ResearchSnapshot(
        payload,expected_sha256,dataset_id,symbol,timeframe
    )

    # Confirmar que o snapshot pode ser aberto e consultado.
    rows=load_ohlcv(symbol,timeframe,snapshot)

    if not rows:
        raise ValueError("SNAPSHOT_EMPTY_SERIES")

    return snapshot


def load_ohlcv(symbol,timeframe,db_path="mind_trader/data/market.sqlite"):
    query=(
        "SELECT ts,open,high,low,close,volume FROM ohlcv "
        "WHERE symbol=? AND timeframe=? ORDER BY ts"
    )

    if isinstance(db_path,ResearchSnapshot):
        snapshot=db_path

        if symbol!=snapshot.symbol or timeframe!=snapshot.timeframe:
            raise ValueError("SNAPSHOT_SERIES_MISMATCH")

        if hashlib.sha256(snapshot.payload).hexdigest()!=snapshot.sha256:
            raise ValueError("SNAPSHOT_HASH_MISMATCH")

        with closing(sqlite3.connect(":memory:")) as con:
            con.deserialize(snapshot.payload)
            con.execute("PRAGMA trusted_schema=OFF")
            con.execute("PRAGMA query_only=ON")

            if con.execute("PRAGMA quick_check").fetchall()!=[("ok",)]:
                raise ValueError("SNAPSHOT_SQLITE_INTEGRITY_FAILED")

            rows=con.execute(query,(symbol,timeframe)).fetchall()

    else:
        p=Path(db_path).resolve(strict=True)

        with closing(sqlite3.connect(
            p.as_uri()+"?mode=ro",uri=True
        )) as con:
            con.execute("PRAGMA trusted_schema=OFF")
            con.execute("PRAGMA query_only=ON")
            rows=con.execute(query,(symbol,timeframe)).fetchall()

    return [
        dict(ts=a,open=b,high=c,low=d,close=e,volume=f)
        for a,b,c,d,e,f in rows
    ]


def sma(vals,n):
    return [None if i+1<n else sum(vals[i+1-n:i+1])/n for i in range(len(vals))]

def metrics(equity, trades):
    if any(not math.isfinite(v) for v in equity):
        raise ValueError("INVALID_EQUITY")
    peak = equity[0] if equity else 0
    dd = 0
    for v in equity:
        peak = max(peak,v)
        dd = max(dd,peak-v)
    if not trades:
        return {"trades":0,"net_profit":0,"max_drawdown":dd,"profit_factor":0,"expectancy":0,"win_rate":0}
    pnl=[t["pnl"] for t in trades]
    wins=[x for x in pnl if x>0]; losses=[x for x in pnl if x<0]
    pf=(sum(wins)/abs(sum(losses))) if losses else (999 if wins else 0)
    return {"trades":len(trades),"net_profit":sum(pnl),"max_drawdown":dd,"profit_factor":pf,"expectancy":statistics.mean(pnl),"win_rate":len(wins)/len(pnl)}

def backtest_sma_cross(
    symbol,timeframe,fast=9,slow=21,
    initial_capital=100000,cost_per_trade=1.0,
    slippage_points=0.0,
    db_path="mind_trader/data/market.sqlite",
    *,
    contract_multiplier=1.0,
    spread_points=0.0,
    price_reference="ASSUMED_MID",
    pnl_converter=None,
    spread_provider=None,
    monetary_contract_path=None,
    monetary_contract_sha256=None,
    account_currency="USD",
    ftmo_metadata_path=None,
    ftmo_volume_lots=None,
    ftmo_commission_per_side=None,
    margin_provider=None,
    rollover_provider=None,
    ftmo_fx_quote_provider=None,
    ftmo_provider_config=None
):
    ftmo_spec = None
    if any(v is not None for v in (ftmo_metadata_path, ftmo_volume_lots, ftmo_commission_per_side, ftmo_fx_quote_provider)):
        from decimal import Decimal
        from mind_trader.app.backtest.causal_financial_authority import load_ftmo_contract_metadata, finite
        if (ftmo_metadata_path is None or ftmo_volume_lots is None
                or ftmo_commission_per_side is None
                or monetary_contract_path is not None or monetary_contract_sha256 is not None
                or pnl_converter is not None):
            raise ValueError("INVALID_FTMO_BINDING")
        ftmo_spec = load_ftmo_contract_metadata(ftmo_metadata_path, symbol=symbol)
        if (ftmo_spec["trade_calc_mode"] not in (0,4)
                or ftmo_spec["account_currency"] != account_currency):
            raise ValueError("UNSUPPORTED_FTMO_PNL_MODEL")
        if ftmo_spec["profit_currency"] != account_currency:
            if not callable(ftmo_fx_quote_provider):
                raise ValueError("FTMO_CAUSAL_FX_REQUIRED")
            from .financial_scenario import convert
            def pnl_converter(amount, timestamp, phase):
                dt = datetime.fromisoformat(timestamp.replace("Z","+00:00"))
                if dt.tzinfo is None:
                    raise ValueError("FX_TIMESTAMP_REQUIRES_OFFSET")
                epoch = dt.timestamp()
                quote = ftmo_fx_quote_provider(ftmo_spec["profit_currency"],epoch,phase)
                return float(convert(Decimal(str(amount)),ftmo_spec["profit_currency"],quote,epoch,900))
        volume = Decimal(str(finite(ftmo_volume_lots)))
        minimum, maximum, step = (Decimal(str(ftmo_spec[k])) for k in
                                   ("volume_min", "volume_max", "volume_step"))
        if not minimum <= volume <= maximum or (volume-minimum) % step:
            raise ValueError("INVALID_FTMO_VOLUME")
        contract_multiplier = float(volume * Decimal(str(ftmo_spec["trade_contract_size"])))
        cost_per_trade = finite(ftmo_commission_per_side)
    if ftmo_provider_config is not None:
        if ftmo_spec is None or margin_provider is not None or rollover_provider is not None:
            raise ValueError("INVALID_FTMO_PROVIDER_BINDING")
        from .financial_scenario import bind_contract_providers, scheduled_rollovers
        config = dict(ftmo_provider_config)
        calendar = config.pop("calendar")
        if not config.get("ftmo_rates_path"):
            raise ValueError("FTMO_RATES_REQUIRED")
        margin_provider, rollover_provider = bind_contract_providers(
            ftmo_metadata_path, symbol=symbol, lots=ftmo_volume_lots,
            rollover_events=scheduled_rollovers(**calendar), **config)
    contract_bound = monetary_contract_path is not None or monetary_contract_sha256 is not None
    if contract_bound:
        if monetary_contract_path is None or monetary_contract_sha256 is None:
            raise ValueError("INCOMPLETE_MONETARY_CONTRACT")
        if pnl_converter is not None:
            raise ValueError("MONETARY_CONTRACT_FX_UNSUPPORTED")
        from mind_trader.app.backtest.causal_financial_authority import load_monetary_contract
        contract_multiplier, cost_per_trade = load_monetary_contract(
            monetary_contract_path, monetary_contract_sha256,
            symbol=symbol, account_currency=account_currency
        )
    if (
        type(fast) is not int
        or type(slow) is not int
        or not 0<fast<slow
    ):
        raise ValueError("INVALID_SMA_PARAMETERS")

    values=(
        initial_capital,cost_per_trade,
        slippage_points,contract_multiplier,
        spread_points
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
            cost_per_trade,
            slippage_points,
            spread_points
        )<0
    ):
        raise ValueError("INVALID_FINANCIAL_PARAMETERS")

    data=load_ohlcv(symbol,timeframe,db_path)

    if len(data)<slow+10:
        raise ValueError("DADOS_INSUFICIENTES_REAIS")

    closes=[x["close"] for x in data]
    f=sma(closes,fast)
    s=sma(closes,slow)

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

    from .financial_scenario import require_free_margin
    if any(p is not None and not callable(p) for p in (margin_provider, rollover_provider)):
        raise ValueError('INVALID_FINANCIAL_PROVIDER')
    if (margin_provider is None) != (rollover_provider is None):
        raise ValueError('INCOMPLETE_FINANCIAL_PROVIDERS')
    margin_events=[]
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

    for i,bar in enumerate(data):

        if entry is not None and rollover_provider is not None:
            swap = rollover_provider(entry["last_ts"], bar["ts"], entry["price"])
            if type(swap) not in (int,float) or not math.isfinite(swap):
                raise ValueError("INVALID_ROLLOVER_CASH")
            cash += swap
            entry["swap"] += swap
            entry["last_ts"] = bar["ts"]

        # Executar apenas sinais de candles anteriores.
        if pending is not None:
            action,signal_index,signal_ts=pending

            if signal_index>=i:
                raise RuntimeError("NONCAUSAL_EXECUTION")

            if action=="BUY" and entry is None:
                fill=bar["open"]+spread_at(bar["ts"],"ENTRY_OPEN",True)+slippage_points

                required=0.0
                if margin_provider is not None:
                    required=margin_provider(fill,bar['ts'])
                    if type(required) not in (int,float) or not math.isfinite(required):
                        raise ValueError('INVALID_MARGIN')
                    try:
                        require_free_margin(cash,0,required,cost_per_trade)
                    except ValueError as exc:
                        if str(exc) != 'INSUFFICIENT_FREE_MARGIN':
                            raise
                        margin_events.append({'ts':bar['ts'],'status':'BLOCKED','required':required})
                        pending=None
                        equity.append(cash)
                        continue
                    margin_events.append({'ts':bar['ts'],'status':'ACCEPTED','required':required})
                cash-=cost_per_trade

                entry={
                    "price":fill,
                    "signal_ts":signal_ts,
                    "fill_ts":bar["ts"],
                    "fill_index":i,
                    "last_ts":bar["ts"], "swap":0.0, "margin":required
                }

            elif action=="SELL" and entry is not None:
                fill=bar["open"]-spread_at(bar["ts"],"EXIT_OPEN",False)-slippage_points

                gross=(
                    fill-entry["price"]
                )*contract_multiplier

                gross_native=gross
                gross=account_pnl(
                    gross_native,bar["ts"],"EXIT_OPEN"
                )

                commission=2*cost_per_trade
                net=gross-commission+entry['swap']

                # Entrada ja debitada anteriormente.
                cash+=gross-cost_per_trade

                trades.append({
                    "entry":entry["price"],
                    "exit":fill,
                    "entry_signal_ts":entry["signal_ts"],
                    "entry_ts":entry["fill_ts"],
                    "entry_index":entry["fill_index"],
                    "exit_signal_ts":signal_ts,
                    "exit_ts":bar["ts"],
                    "exit_index":i,
                    "ts":bar["ts"],
                    "gross_pnl":gross,
                    "gross_pnl_native":gross_native,
                    "pnl_conversion_applied":pnl_converter is not None,
                    "commission":commission,
                    "swap":entry["swap"],
                    "pnl":net
                })

                entry=None

            pending=None

        # Avaliacao de patrimonio no fechamento.
        if entry is None:
            marked=cash
        else:
            liquidation=(
                bar["close"]-spread_at(bar["ts"],"BAR_CLOSE",False)-slippage_points
            )

            floating_native=(
                liquidation-entry["price"]
            )*contract_multiplier

            floating_account=account_pnl(
                floating_native,bar["ts"],"BAR_CLOSE"
            )

            marked=(
                cash+floating_account-cost_per_trade
            )

        equity.append(marked)

        # Sinal produzido somente apos o fechamento.
        if i==0:
            continue

        if any(
            v is None
            for v in (f[i-1],s[i-1],f[i],s[i])
        ):
            continue

        buy=f[i-1]<=s[i-1] and f[i]>s[i]
        sell=f[i-1]>=s[i-1] and f[i]<s[i]

        if buy and entry is None:
            pending=("BUY",i,bar["ts"])

        elif sell and entry is not None:
            pending=("SELL",i,bar["ts"])

    m=metrics(equity,trades)

    realized=sum(t["pnl"] for t in trades)
    open_commission=cost_per_trade if entry else 0.0

    expected_cash=(
        initial_capital+realized-open_commission+(entry['swap'] if entry else 0.0)
    )

    if not math.isclose(
        cash,expected_cash,
        rel_tol=1e-10,abs_tol=1e-8
    ):
        raise RuntimeError("CASH_RECONCILIATION_FAILED")

    return {
        "symbol":symbol,
        "timeframe":timeframe,
        "strategy":"SMA_CROSS",
        "params":{
            "fast":fast,
            "slow":slow,
            "cost_per_trade":cost_per_trade,
            "slippage_points":slippage_points,
            "spread_points":spread_points,
            "contract_multiplier":contract_multiplier
        },
        "metrics":m,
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
            "cash_reconciled":True,
            "open_swap":entry["swap"] if entry else 0.0,
            "used_margin":entry["margin"] if entry else 0.0,
            "free_margin":equity[-1]-(entry["margin"] if entry else 0.0),
            "margin_events":margin_events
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
        "monetary_contract_hash_verified":contract_bound,
        "monetary_contract_sha256":monetary_contract_sha256 if contract_bound else None,
        "ftmo_metadata":ftmo_spec,
        "ftmo_volume_lots":ftmo_volume_lots if ftmo_spec else None,
        "ftmo_commission_basis":"ASSUMED_PER_POSITION_SIDE" if ftmo_spec else None,
        "monetary_authority_verified":False,
        "broker_costs_verified":False,
        "swap_model_verified":False,
        "currency_conversion_verified":False,
        "edge_claim":"NONE",
        "decision":"RESEARCH_ONLY_NOT_PROMOTED",
        "scientific_edge_certified":False,
        "promotion_allowed":False
    }

def walk_forward(symbol,timeframe,windows=3,db_path="mind_trader/data/market.sqlite"):
    data=load_ohlcv(symbol,timeframe,db_path)
    if len(data)<90: raise ValueError("WALK_FORWARD_REQUER_90_BARRAS_REAIS")
    if type(windows) is not int or windows < 1:
        raise ValueError("INVALID_WINDOWS")
    if len(data)//windows < 31:
        raise ValueError("INSUFFICIENT_WINDOW_DATA")
    chunk=len(data)//windows
    results=[]
    for w in range(windows):
        start=w*chunk; end=(w+1)*chunk if w<windows-1 else len(data)
        with tempfile.TemporaryDirectory(prefix="eldora_wf_") as workdir:
            tmp=str(Path(workdir)/"window.sqlite")
            con=db(tmp)
            for x in data[start:end]:
                con.execute("INSERT OR IGNORE INTO ohlcv(symbol,timeframe,ts,open,high,low,close,volume,source_file,ingested_at) VALUES(?,?,?,?,?,?,?,?,?,?)",(symbol,timeframe,x["ts"],x["open"],x["high"],x["low"],x["close"],x["volume"],"walk_forward_slice",datetime.now(UTC).isoformat()))
            con.commit(); con.close()
            try: results.append(backtest_sma_cross(symbol,timeframe,db_path=tmp))
            except Exception as e: results.append({"error":str(e)})
    stable=all(("metrics" in r and r["metrics"]["trades"]>0) for r in results)
    return {"windows":windows,"results":results,"stable":stable,"decision":"NOT_PROMOTED" if not stable else "CANDIDATE_REQUIRES_MORE_VALIDATION"}

def save_report(report,path="mind_trader/reports/P8.28_report.json"):
    Path(path).parent.mkdir(parents=True,exist_ok=True)
    Path(path).write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
    return path
