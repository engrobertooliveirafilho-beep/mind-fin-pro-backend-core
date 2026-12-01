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
import threading
from functools import wraps
from contextlib import closing

def _atomic(method):
    @wraps(method)
    def wrapped(self, *args, **kwargs):
        with self._transaction_lock:
            return transaction(self, *args, **kwargs)

    def transaction(self, *args, **kwargs):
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

        try:
            self._export_audit()
        except (OSError, sqlite3.Error):
            if isinstance(result, dict):
                result["audit_export_pending"] = True
        return result
    return wrapped


class _TransactionalPaperSession(PaperTradingSessionManager):

    def __init__(self, *args, tick_archive_path=None, **kwargs):
        super().__init__(*args, **kwargs)
        self._quote_provider = None
        if tick_archive_path is not None:
            from mind_trader.app.execution.mt5_tick_authority import bind_ger40_archive
            self._quote_provider = bind_ger40_archive(tick_archive_path)
        self.database_path = self.session_path.with_suffix(
            ".sqlite3"
        )
        self._connection = None
        self._transaction_lock = threading.RLock()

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

        if self.session_path.exists() or (
            self.ledger_path.exists()
            and not self._connection.execute(
                "SELECT 1 FROM events LIMIT 1"
            ).fetchone()
        ):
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
        if s and (
            s.get("floating_pnl", 0) != 0
            or self._active_exposure(s["session_id"])[1] > 0
        ):
            return {
                "decision": "BLOCK_UNRECONCILED_EXPOSURE",
                "production": "BLOCKED"
            }
        return super().close_session(*args, **kwargs)

    @_atomic
    def record_trade_result(self, pnl):
        s = self._read_session()
        if s and (
            s.get("floating_pnl", 0) != 0
            or self._active_exposure(s["session_id"])[1] > 0
        ):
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

        if self._active_exposure(s["session_id"])[1]:
            raise ValueError("POSITION_MARK_REQUIRED")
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
                    ) + self._position_equity(s["session_id"])["floating_loss"]

        return super().pre_trade_check(
            risk_amount, open_risk
        )

    @_atomic
    def daily_summary(self):
        result = super().daily_summary()
        s = self._read_session()

        if s:
            positions = self._position_equity(s["session_id"])
            floating = s.get("floating_pnl", 0.0) + positions["floating_pnl"]
            result.update(positions)
            result["total_pnl"] = s["total_pnl"]
            result["equity_pnl"] = s["total_pnl"] + floating
            result["floating_pnl"] = floating
            result["daily_equity_pnl"] = (
                s["daily_pnl"] + floating
            )
            result["total_equity_pnl"] = (
                s["total_pnl"] + floating
            )

        return result



    def _ensure_orders(self):
        self._connection.execute("""
            CREATE TABLE IF NOT EXISTS paper_orders (
                order_id TEXT PRIMARY KEY,
                session_id TEXT NOT NULL,
                fingerprint TEXT NOT NULL,
                risk REAL NOT NULL CHECK(risk > 0),
                status TEXT NOT NULL,
                result TEXT
            )
        """)

    def _active_exposure(self, session_id):
        self._ensure_orders()
        return self._connection.execute("""
            SELECT COALESCE(SUM(risk),0),COUNT(*)
            FROM paper_orders
            WHERE session_id=?
            AND status IN ('RESERVED','FILLED')
        """,(session_id,)).fetchone()

    @_atomic
    def execute_atomic(self, order_id, fingerprint, trade, execute):
        self._ensure_orders()

        def reject(reason):
            result = {
                "decision":reason,
                "order_status":"SIMULATED_REJECTED",
                "production":"BLOCKED",
                "live":"FORBIDDEN"
            }
            self._ledger({"type":"ORDER_REJECTED",**result})
            return result

        if not isinstance(order_id,str) or not order_id.strip():
            return reject("BLOCK_MISSING_ORDER_ID")

        existing = self._connection.execute(
            "SELECT fingerprint,result FROM paper_orders WHERE order_id=?",
            (order_id,)
        ).fetchone()

        if existing:
            if existing[0] != fingerprint:
                return reject("ORDER_ID_CONFLICT")
            return reject("DUPLICATE_ORDER")

        state = self._read_session()

        if not state or state["status"] != "OPEN":
            return reject("BLOCKED_PAPER_SESSION")

        state = self._advance(state)
        exposure,count = self._active_exposure(state["session_id"])

        authority = {
            "daily_pnl":state["daily_pnl"],
            "total_pnl":state["total_pnl"],
            "open_risk":exposure,
            "daily_trades":state["trades"] + count,
            "loss_streak":state["loss_streak"]
        }

        for key,value in authority.items():
            if key in trade and trade[key] != value:
                return reject("BLOCK_FINANCIAL_STATE_MISMATCH")

        risk = trade.get("risk_amount")

        if type(risk) not in (int,float):
            return reject("BLOCK_INVALID_RISK")

        if not math.isfinite(risk) or risk <= 0:
            return reject("BLOCK_INVALID_RISK")

        if authority["daily_trades"] >= state["max_daily_trades"]:
            return reject("BLOCK_MAX_DAILY_TRADES")

        check = self.pre_trade_check(risk,exposure)

        if not check["allowed"]:
            return reject(check["decision"])

        self._connection.execute("""
            INSERT INTO paper_orders
            VALUES(?,?,?,?,?,NULL)
        """,(order_id,state["session_id"],fingerprint,risk,"RESERVED"))

        payload = dict(trade)
        payload.update(authority)

        contract = None
        if "volume_lots" in trade:
            from decimal import Decimal
            from mind_trader.app.backtest.causal_financial_authority import load_ftmo_contract_metadata, finite
            try:
                spec = load_ftmo_contract_metadata(
                    "reports/evidence/FTMO_MONETARY_20261130/FTMO_CONTRACT_METADATA.json",
                    symbol=trade["symbol"])
                lots = Decimal(str(finite(trade["volume_lots"])))
                lo, hi, step = (Decimal(str(spec[k])) for k in
                                ("volume_min","volume_max","volume_step"))
                if not lo <= lots <= hi or (lots-lo) % step or spec["profit_currency"] != "USD":
                    raise ValueError("UNSUPPORTED_MONETARY_CONTRACT")
                cfg, validation = load_ftmo_config(self.ftmo_config_path)
                if not validation["valid"] or validation["hash"] != state["ftmo_config_hash"]:
                    raise ValueError("CONFIG_CHANGED")
                if lots > Decimal(str(finite(cfg["max_position_size"]))):
                    raise ValueError("POSITION_SIZE_LIMIT")
                from mind_trader.app.execution.paper_fill_model import simulate_fill
                fill = simulate_fill(trade, cfg["spread"], cfg["slippage"], cfg["commission"])
                if not fill["filled"]:
                    raise ValueError("INVALID_FILL")
                multiplier = lots * Decimal(str(spec["trade_contract_size"]))
                costs = Decimal(str(fill["spread"]))/2 + Decimal(str(fill["slippage"]))
                stop = Decimal(str(trade["stop"]))
                stop_fill = stop-costs if fill["side"] == "BUY" else stop+costs
                required = abs(Decimal(str(fill["fill_price"]))-stop_fill)*multiplier + 2*Decimal(str(fill["commission"]))
                if stop_fill <= 0 or Decimal(str(risk)) < required:
                    raise ValueError("INSUFFICIENT_RESERVED_RISK")
                contract = dict(spec, volume_lots=str(lots), multiplier=str(multiplier),
                                fill=fill, config_hash=validation["hash"])
            except (ValueError, TypeError, KeyError, OSError, ArithmeticError):
                self._connection.execute("DELETE FROM paper_orders WHERE order_id=?", (order_id,))
                return reject("BLOCK_MONETARY_CONTRACT")
        result = execute(payload)
        if contract is not None and result.get("decision") == "ACCEPT_SIMULATED_ORDER":
            if result.get("paper_broker", {}).get("fill") != contract["fill"]:
                raise ValueError("MONETARY_FILL_MISMATCH")
            result["monetary_contract"] = contract
        if contract is not None and result.get("decision") == "ACCEPT_SIMULATED_ORDER":
            result["position_mark"] = self._calculate_position_mark(contract, contract["fill"]["requested_entry"])
            result["position_mark"]["ts"] = self._timestamp()
        accepted = result.get("decision") == "ACCEPT_SIMULATED_ORDER"
        status = "FILLED" if accepted else "REJECTED"

        self._connection.execute("""
            UPDATE paper_orders SET status=?,result=?
            WHERE order_id=?
        """,(status,json.dumps(result,allow_nan=False),order_id))

        self._ledger({
            "type":"ORDER_EXECUTION",
            "order_id":order_id,
            "status":status,
            "result":result
        })

        return result

    @_atomic
    def exposure_summary(self):
        state = self._read_session()
        if not state:
            return {"open_risk":0,"active_orders":0}
        risk,count = self._active_exposure(state["session_id"])
        return {"open_risk":risk,"active_orders":count, **self._position_equity(state["session_id"])}


    def _verified_quote(self, contract, result):
        if self._quote_provider is None:
            raise ValueError("QUOTE_AUTHORITY_UNAVAILABLE")
        now = datetime.fromisoformat(self._timestamp())
        quote = self._quote_provider(contract["symbol"], int(now.timestamp()*1000))
        previous = result.get("position_mark", {}).get("quote", {})
        if quote["quote_epoch_ms"] < previous.get("quote_epoch_ms", 0):
            raise ValueError("QUOTE_REGRESSION")
        if quote["quote_epoch_ms"] < int(datetime.fromisoformat(result["ts"]).timestamp()*1000):
            raise ValueError("QUOTE_BEFORE_POSITION")
        return quote

    def _calculate_position_mark(self, contract, mid, *, quote=None):
        from decimal import Decimal
        from mind_trader.app.backtest.causal_financial_authority import finite
        price = Decimal(str(finite(mid)))
        fill = contract["fill"]
        direction = 1 if fill["side"] == "BUY" else -1
        costs = Decimal(str(fill["spread"]))/2 + Decimal(str(fill["slippage"]))
        exit_fill = price-direction*costs
        if quote is not None:
            exit_fill = Decimal(str(quote["bid"] if direction == 1 else quote["ask"])) - direction*Decimal(str(fill["slippage"]))
        if price <= 0 or exit_fill <= 0:
            raise ValueError("INVALID_MARK_PRICE")
        multiplier = Decimal(contract["multiplier"])
        gross = direction*(exit_fill-Decimal(str(fill["fill_price"])))*multiplier
        commission = 2*Decimal(str(fill["commission"]))
        return {"mid":str(price),"exit_fill":str(exit_fill),
                "gross_pnl":str(gross),"commission":str(commission),
                "pnl":finite(float(gross-commission)),
                "notional":finite(float(price*multiplier))}

    def _position_equity(self, session_id):
        self._ensure_orders()
        rows = self._connection.execute(
            "SELECT order_id,result FROM paper_orders WHERE session_id=? AND status='FILLED'",
            (session_id,)).fetchall()
        marks = {}
        unmarked = []
        for order_id, raw in rows:
            mark = json.loads(raw or "{}").get("position_mark")
            if mark is None:
                unmarked.append(order_id)
            else:
                marks[order_id] = mark
        return {"position_marks":marks,"unmarked_orders":unmarked,
                "floating_pnl":math.fsum(m["pnl"] for m in marks.values()),
                "floating_loss":math.fsum(max(0,-m["pnl"]) for m in marks.values()),
                "gross_notional":math.fsum(m["notional"] for m in marks.values()),
                "equity_complete":not unmarked}

    @_atomic
    def mark_position(self, order_id, mid=None):
        self._ensure_orders()
        state = self._read_session()
        row = self._connection.execute(
            "SELECT session_id,status,result FROM paper_orders WHERE order_id=?",
            (order_id,)).fetchone()
        if not state or state["status"] != "OPEN" or not row or row[0] != state["session_id"] or row[1] != "FILLED":
            return {"decision":"BLOCK_POSITION_STATE"}
        result = json.loads(row[2])
        contract = result.get("monetary_contract")
        if not contract:
            return {"decision":"BLOCK_LEGACY_MONETARY_CONTRACT"}
        now = self._timestamp()
        if result["ts"][:10] != now[:10]:
            return {"decision":"BLOCK_ROLLOVER_AUTHORITY_REQUIRED"}
        try:
            if mid is not None:
                return {"decision":"BLOCK_ARBITRARY_PRICE"}
            quote = self._verified_quote(contract, result)
            mark = self._calculate_position_mark(contract, (quote["bid"]+quote["ask"])/2, quote=quote)
            mark["quote"] = quote
        except (ValueError, TypeError, ArithmeticError):
            return {"decision":"BLOCK_INVALID_MARK"}
        self._advance(state)
        mark["ts"] = now
        result["position_mark"] = mark
        self._connection.execute("UPDATE paper_orders SET result=? WHERE order_id=?",
                                 (json.dumps(result,allow_nan=False),order_id))
        return self._ledger({"type":"POSITION_MARK","decision":"POSITION_MARKED",
                             "order_id":order_id,**mark,"production":"BLOCKED"})

    @_atomic
    def settle_position(self, order_id, exit_mid=None):
        """Full same-currency intraday PAPER settlement; no caller PnL."""
        from decimal import Decimal
        from mind_trader.app.backtest.causal_financial_authority import finite
        self._ensure_orders()
        def reject(reason):
            return self._ledger({"type":"SETTLEMENT_REJECTED","order_id":order_id,
                                 "decision":reason,"production":"BLOCKED","live":"FORBIDDEN"})
        if exit_mid is not None:
            return reject("BLOCK_ARBITRARY_PRICE")
        row = self._connection.execute(
            "SELECT session_id,status,result FROM paper_orders WHERE order_id=?", (order_id,)).fetchone()
        if not row:
            return reject("BLOCK_UNKNOWN_POSITION")
        result = json.loads(row[2] or "{}")
        if row[1] == "SETTLED":
            previous = result["settlement"]
            return dict(previous, duplicate=True)
        state = self._read_session()
        if not state or state["status"] != "OPEN" or row[0] != state["session_id"] or row[1] != "FILLED":
            return reject("BLOCK_POSITION_STATE")
        contract = result.get("monetary_contract")
        if not contract:
            return reject("BLOCK_LEGACY_MONETARY_CONTRACT")
        if state.get("floating_pnl",0) != 0:
            return reject("BLOCK_UNALLOCATED_FLOATING_PNL")
        if result["ts"][:10] != self._timestamp()[:10]:
            return reject("BLOCK_ROLLOVER_AUTHORITY_REQUIRED")
        try:
            quote = self._verified_quote(contract, result)
            price = Decimal(str((quote["bid"]+quote["ask"])/2))
            mark = self._calculate_position_mark(contract, float(price), quote=quote)
        except (ValueError, TypeError, ArithmeticError, KeyError):
            return reject("BLOCK_QUOTE_AUTHORITY")
        fill = contract["fill"]
        direction = 1 if fill["side"] == "BUY" else -1
        exit_fill = Decimal(mark["exit_fill"])
        if exit_fill <= 0:
            return reject("BLOCK_INVALID_EXIT")
        gross = direction*(exit_fill-Decimal(str(fill["fill_price"])))*Decimal(contract["multiplier"])
        commission = 2*Decimal(str(fill["commission"]))
        pnl = finite(float(gross-commission))
        state = self._advance(state)
        state["daily_pnl"] += pnl
        state["total_pnl"] += pnl
        state["trades"] += 1
        state["loss_streak"] = state["loss_streak"]+1 if pnl < 0 else 0
        settlement = {"decision":"POSITION_SETTLED","order_id":order_id,
                      "exit_mid":str(price),"exit_fill":str(exit_fill),"quote":quote,
                      "gross_pnl":str(gross),"commission":str(commission),
                      "swap":0,"pnl":pnl,"production":"BLOCKED","live":"FORBIDDEN",
                      "monetary_authority_verified":False}
        result["settlement"] = settlement
        self._connection.execute("UPDATE paper_orders SET status='SETTLED',result=? WHERE order_id=?",
                                 (json.dumps(result,allow_nan=False),order_id))
        self._write_session(state)
        self._ledger({"type":"POSITION_SETTLED",**settlement})
        return settlement


PaperTradingSessionManager = _TransactionalPaperSession
