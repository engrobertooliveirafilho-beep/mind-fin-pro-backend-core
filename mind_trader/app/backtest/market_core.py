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

def backtest_sma_cross(symbol,timeframe,fast=9,slow=21,initial_capital=100000,cost_per_trade=1.0,slippage_points=0.0,db_path="mind_trader/data/market.sqlite"):
    data=load_ohlcv(symbol,timeframe,db_path)
    if len(data)<slow+10: raise ValueError("DADOS_INSUFICIENTES_REAIS")
    closes=[x["close"] for x in data]; f=sma(closes,fast); s=sma(closes,slow)
    cash=initial_capital; pos=0; entry=0; trades=[]; equity=[cash]
    for i in range(1,len(data)):
        if f[i-1] is None or s[i-1] is None: continue
        buy=f[i-1]<=s[i-1] and f[i]>s[i]
        sell=f[i-1]>=s[i-1] and f[i]<s[i]
        price=data[i]["close"]
        if buy and pos==0:
            pos=1; entry=price+slippage_points; cash-=cost_per_trade
        elif sell and pos==1:
            exitp=price-slippage_points; pnl=exitp-entry-cost_per_trade
            cash+=pnl; trades.append({"entry":entry,"exit":exitp,"pnl":pnl,"ts":data[i]["ts"]}); pos=0
        equity.append(cash + ((price-entry) if pos else 0))
    m=metrics(equity,trades)
    report={"symbol":symbol,"timeframe":timeframe,"strategy":"SMA_CROSS","params":{"fast":fast,"slow":slow,"cost_per_trade":cost_per_trade,"slippage_points":slippage_points},"metrics":m,"edge_claim":"NONE","decision":"RESEARCH_ONLY_NOT_PROMOTED"}
    report["trades"] = trades
    return report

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
