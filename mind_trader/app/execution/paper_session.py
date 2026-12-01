import json, uuid, math
from pathlib import Path
from datetime import datetime, UTC
from mind_trader.app.risk.ftmo_ruleset import load_ftmo_config, projected_loss

def _now(): return datetime.now(UTC).isoformat()

class PaperTradingSessionManager:
    def __init__(self, session_path="mind_trader/logs/P8.48_PAPER_SESSION.json", ledger_path="mind_trader/logs/P8.48_PAPER_DAY_LEDGER.jsonl", ftmo_config_path="mind_trader/config/ftmo_ruleset.json", *, clock=None):
        self.session_path=Path(session_path)
        self.ledger_path=Path(ledger_path)
        self.ftmo_config_path=ftmo_config_path
        self.clock=clock or (lambda: datetime.now(UTC))

    def _timestamp(self):
        t=self.clock()
        if not isinstance(t,datetime) or t.utcoffset() is None:
            raise ValueError("INVALID_HISTORICAL_CLOCK")
        return t.astimezone(UTC).isoformat()

    def _advance(self,s):
        now=self._timestamp()
        previous=s.get("last_ts",s["opened_at"])
        if datetime.fromisoformat(now)<datetime.fromisoformat(previous):
            raise ValueError("CLOCK_REGRESSION")
        if now[:10]!=previous[:10]:
            s["daily_pnl"]=0.0
            s["trades"]=0
        s["last_ts"]=now
        self._write_session(s)
        return s

    def _write_session(self, s):
        self.session_path.parent.mkdir(parents=True,exist_ok=True)
        self.session_path.write_text(json.dumps(s,ensure_ascii=False,indent=2),encoding="utf-8")
        return s

    def _read_session(self):
        if not self.session_path.exists(): return None
        return json.loads(self.session_path.read_text(encoding="utf-8"))

    def _ledger(self, event):
        self.ledger_path.parent.mkdir(parents=True,exist_ok=True)
        event["event_id"]=str(uuid.uuid4())
        event["ts"]=self._timestamp()
        with open(self.ledger_path,"a",encoding="utf-8") as f:
            f.write(json.dumps(event,ensure_ascii=False)+"\n")
        return event

    def open_session(self, account_id="PAPER_FTMO_SIM"):
        cfg,val=load_ftmo_config(self.ftmo_config_path)
        if not cfg or not val["valid"]:
            return {"decision":"BLOCK_SESSION_INVALID_FTMO_CONFIG","validation":val,"production":"BLOCKED"}
        existing=self._read_session()
        if existing and existing.get("status")=="OPEN":
            return {"decision":"SESSION_ALREADY_OPEN","session":existing,"production":"BLOCKED"}
        s={
            "session_id":str(uuid.uuid4()),
            "account_id":account_id,
            "status":"OPEN",
            "opened_at":self._timestamp(),
            "closed_at":None,
            "daily_pnl":0.0,
            "total_pnl":0.0,
            "max_total_loss":cfg["max_total_loss"],
            "last_ts":self._timestamp(),
            "trades":0,
            "loss_streak":0,
            "max_daily_trades":cfg["max_daily_trades"],
            "max_daily_loss":cfg["max_daily_loss"],
            "profit_target":cfg["profit_target"],
            "ftmo_config_hash":val["hash"],
            "production":"BLOCKED",
            "edge_claim":"NONE"
        }
        self._write_session(s)
        self._ledger({"type":"SESSION_OPENED","session_id":s["session_id"],"ftmo_config_hash":val["hash"]})
        return {"decision":"SESSION_OPENED","session":s,"production":"BLOCKED"}

    def close_session(self, reason="MANUAL_CLOSE"):
        s=self._read_session()
        if not s or s.get("status")!="OPEN":
            return {"decision":"NO_OPEN_SESSION","production":"BLOCKED"}
        s["status"]="CLOSED"
        s["closed_at"]=self._timestamp()
        s["close_reason"]=reason
        self._write_session(s)
        self._ledger({"type":"SESSION_CLOSED","session_id":s["session_id"],"reason":reason,"daily_pnl":s["daily_pnl"],"trades":s["trades"]})
        return {"decision":"SESSION_CLOSED","session":s,"production":"BLOCKED"}

    def pre_trade_check(self, risk_amount, open_risk=0.0):
        s=self._read_session()
        if not s: return {"allowed":False,"decision":"BLOCK_NO_SESSION","production":"BLOCKED"}
        if s.get("status")!="OPEN": return {"allowed":False,"decision":"BLOCK_SESSION_CLOSED","production":"BLOCKED"}
        s=self._advance(s)
        if s["trades"] >= s["max_daily_trades"]: return {"allowed":False,"decision":"BLOCK_MAX_DAILY_TRADES","production":"BLOCKED"}
        try:
            projected=projected_loss(
                s["daily_pnl"],open_risk,risk_amount
            )
        except (TypeError,ValueError,OverflowError):
            return {"allowed":False,"decision":"BLOCK_INVALID_RISK_INPUT","production":"BLOCKED"}
        if projected > s["max_daily_loss"]: return {"allowed":False,"decision":"BLOCK_DAILY_LOSS_LIMIT","production":"BLOCKED"}
        if projected_loss(s["total_pnl"],open_risk,risk_amount)>s["max_total_loss"]:
            return {"allowed":False,"decision":"BLOCK_TOTAL_LOSS_LIMIT","production":"BLOCKED"}
        return {"allowed":True,"decision":"ALLOW_PAPER_TRADE","session_id":s["session_id"],"production":"BLOCKED"}

    def record_trade_result(self, pnl):
        s=self._read_session()
        if not s or s.get("status")!="OPEN":
            return {"decision":"BLOCK_RECORD_NO_OPEN_SESSION","production":"BLOCKED"}
        if type(pnl) not in (int,float) or not math.isfinite(pnl):
            return {"decision":"BLOCK_INVALID_PNL","production":"BLOCKED"}
        pnl=float(pnl)
        s=self._advance(s)
        s["total_pnl"] += pnl
        s["trades"] += 1
        s["daily_pnl"] += pnl
        s["loss_streak"] = s["loss_streak"] + 1 if pnl < 0 else 0
        self._write_session(s)
        self._ledger({"type":"TRADE_RESULT","session_id":s["session_id"],"pnl":pnl,"daily_pnl":s["daily_pnl"],"trades":s["trades"]})
        return {"decision":"TRADE_RECORDED","session":s,"production":"BLOCKED"}

    def daily_summary(self):
        s=self._read_session()
        if not s:
            return {"decision":"NO_SESSION_SUMMARY","production":"BLOCKED"}
        return {
            "decision":"DAILY_SUMMARY",
            "session_id":s["session_id"],
            "status":s["status"],
            "daily_pnl":s["daily_pnl"],
            "trades":s["trades"],
            "loss_streak":s["loss_streak"],
            "ftmo_config_hash":s["ftmo_config_hash"],
            "production":"BLOCKED",
            "edge_claim":"NONE"
        }


# SQLite: autoridade transacional PAPER.
import sqlite3
from functools import wraps
from contextlib import closing

def _atomic(method):
    @wraps(method)
    def wrapped(self, *args, **kwargs):
        if getattr(self, "_connection", None) is not None:
            return method(self, *args, **kwargs)

        with closing(self._connect()) as con:
            con.execute("BEGIN IMMEDIATE")
            self._connection = con
            try:
                result = method(self, *args, **kwargs)
                if method.__name__ == "pre_trade_check":
                    self._ledger({
                        "type": "TRADE_AUTHORIZATION",
                        "allowed": result["allowed"],
                        "decision": result["decision"],
                        "inputs": repr((args, kwargs)),
                        "production": "BLOCKED"
                    })
                con.commit()
            except BaseException:
                con.rollback()
                raise
            finally:
                self._connection = None

        self._export_audit()
        return result
    return wrapped


class _TransactionalPaperSession(PaperTradingSessionManager):

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.database_path = self.session_path.with_suffix(
            ".sqlite3"
        )
        self._connection = None

    def _connect(self):
        self.database_path.parent.mkdir(
            parents=True, exist_ok=True
        )
        con = sqlite3.connect(
            self.database_path, timeout=30
        )
        try:
            con.execute("PRAGMA synchronous=FULL")
            con.execute("PRAGMA journal_mode=WAL")
            con.execute("""
                CREATE TABLE IF NOT EXISTS state (
                    id INTEGER PRIMARY KEY CHECK(id=1),
                    payload TEXT NOT NULL
                )
            """)
            con.execute("""
                CREATE TABLE IF NOT EXISTS events (
                    seq INTEGER PRIMARY KEY AUTOINCREMENT,
                    payload TEXT NOT NULL
                )
            """)
            con.commit()
            return con
        except BaseException:
            con.close()
            raise

    def _read_session(self):
        row = self._connection.execute(
            "SELECT payload FROM state WHERE id=1"
        ).fetchone()

        if row:
            return json.loads(row[0])

        if self.session_path.exists() or self.ledger_path.exists():
            raise RuntimeError(
                "LEGACY_STATE_RECONCILIATION_REQUIRED"
            )

        return None

    def _write_session(self, s):
        self._connection.execute(
            """INSERT INTO state(id,payload) VALUES(1,?)
               ON CONFLICT(id) DO UPDATE
               SET payload=excluded.payload""",
            (json.dumps(s, allow_nan=False),)
        )
        return s

    def _ledger(self, event):
        event = dict(event)
        event["event_id"] = str(uuid.uuid4())
        event["ts"] = self._timestamp()

        self._connection.execute(
            "INSERT INTO events(payload) VALUES(?)",
            (json.dumps(event, allow_nan=False),)
        )
        return event

    def _export_audit(self):
        import os
        import tempfile

        self.ledger_path.parent.mkdir(
            parents=True, exist_ok=True
        )

        with closing(self._connect()) as con:
            con.execute("BEGIN IMMEDIATE")
            rows = con.execute(
                "SELECT payload FROM events ORDER BY seq"
            ).fetchall()

            fd, name = tempfile.mkstemp(
                dir=self.ledger_path.parent
            )
            try:
                with os.fdopen(
                    fd, "w", encoding="utf-8"
                ) as f:
                    for row in rows:
                        f.write(row[0] + "\n")
                    f.flush()
                    os.fsync(f.fileno())

                os.replace(name, self.ledger_path)
                con.commit()
            finally:
                if os.path.exists(name):
                    os.unlink(name)

    @_atomic
    def open_session(self, *args, **kwargs):
        return super().open_session(*args, **kwargs)

    @_atomic
    def close_session(self, *args, **kwargs):
        s = self._read_session()
        if s and s.get("floating_pnl", 0) != 0:
            return {
                "decision": "BLOCK_UNRECONCILED_EXPOSURE",
                "production": "BLOCKED"
            }
        return super().close_session(*args, **kwargs)

    @_atomic
    def record_trade_result(self, pnl):
        s = self._read_session()
        if s and s.get("floating_pnl", 0) != 0:
            return {
                "decision": "BLOCK_UNRECONCILED_EXPOSURE",
                "production": "BLOCKED"
            }
        return super().record_trade_result(pnl)

    @_atomic
    def update_floating_pnl(self, pnl):
        if type(pnl) not in (int, float) or not math.isfinite(pnl):
            raise ValueError("INVALID_FLOATING_PNL")

        s = self._read_session()
        if not s or s["status"] != "OPEN":
            raise ValueError("NO_OPEN_SESSION")

        s = self._advance(s)
        s["floating_pnl"] = float(pnl)
        self._write_session(s)

        self._ledger({
            "type": "MARK_TO_MARKET",
            "session_id": s["session_id"],
            "floating_pnl": pnl
        })
        return s

    @_atomic
    def pre_trade_check(self, risk_amount, open_risk=0.0):
        s = self._read_session()

        if s and s["status"] == "OPEN":
            if type(open_risk) in (int, float):
                if math.isfinite(open_risk) and open_risk >= 0:
                    open_risk += max(
                        0.0, -s.get("floating_pnl", 0.0)
                    )

        return super().pre_trade_check(
            risk_amount, open_risk
        )

    @_atomic
    def daily_summary(self):
        result = super().daily_summary()
        s = self._read_session()

        if s:
            floating = s.get("floating_pnl", 0.0)
            result["floating_pnl"] = floating
            result["daily_equity_pnl"] = (
                s["daily_pnl"] + floating
            )
            result["total_equity_pnl"] = (
                s["total_pnl"] + floating
            )

        return result


PaperTradingSessionManager = _TransactionalPaperSession
