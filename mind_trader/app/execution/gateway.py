import json, uuid, hashlib
from pathlib import Path
from datetime import datetime, UTC
from mind_trader.app.engines.core import RiskGuardian, FTMOGuardian, FTMOConfig, TradeIntent
from mind_trader.app.engines.regime_detection import require_defined_regime
from mind_trader.app.validation.adversarial_ai import AdversarialValidationEngine
from mind_trader.app.risk.ftmo_ruleset import load_ftmo_config, audit_rule_application
from mind_trader.app.execution.paper_session import PaperTradingSessionManager
from mind_trader.app.execution.paper_broker_adapter import paper_route_order
from mind_trader.app.security.institutional_live_lock import institutional_live_lock

ALLOWED_MODES={"PAPER","REPLAY","MICRO_SIM"}
LIVE_MODE_TO_ACTION={"LIVE":"LIVE_TRADE","PRODUCTION":"PRODUCTION_TRADE","REAL_MONEY":"REAL_MONEY_TRADE","FTMO_REAL":"FTMO_REAL_TRADE","BROKER":"BROKER_SEND_ORDER"}

def write_execution_ledger(event,path="mind_trader/logs/P8.41_EXECUTION_LEDGER.jsonl"):
    Path(path).parent.mkdir(parents=True,exist_ok=True)
    event["execution_id"]=str(uuid.uuid4())
    event["ts"]=datetime.now(UTC).isoformat()
    with open(path,"a",encoding="utf-8") as f:
        f.write(json.dumps(event,ensure_ascii=False)+"\n")
    return event

def ftmo_config_from_ruleset(config):
    return FTMOConfig(account_size=config["account_size"],profit_target=config["profit_target"],max_daily_loss=config["max_daily_loss"],max_total_loss=config["max_total_loss"],max_daily_trades=config["max_daily_trades"],allowed_symbols=tuple(config["allowed_symbols"]),restricted_symbols=tuple(config["restricted_symbols"]),restricted_news_events=config["restricted_news_events"])

class ExecutionGateway:
    def __init__(self, ledger_path="mind_trader/logs/P8.41_EXECUTION_LEDGER.jsonl", ftmo_config_path="mind_trader/config/ftmo_ruleset.json", paper_session_path="mind_trader/logs/P8.48_PAPER_SESSION.json", paper_day_ledger_path="mind_trader/logs/P8.48_PAPER_DAY_LEDGER.jsonl", paper_broker_ledger_path="mind_trader/logs/P8.95_PAPER_BROKER_LEDGER.jsonl", *, paper_clock=None, paper_quote_provider=None):
        self.risk=RiskGuardian()
        cfg,val=load_ftmo_config(ftmo_config_path)
        self.ftmo_config_valid=val
        self.ftmo_ruleset=cfg
        self.ftmo=FTMOGuardian(ftmo_config_from_ruleset(cfg)) if cfg and val["valid"] else None
        self.adv=AdversarialValidationEngine()
        self.ledger_path=ledger_path
        if paper_clock is not None and not callable(paper_clock):
            raise TypeError("INVALID_PAPER_CLOCK")
        if paper_quote_provider is not None and not callable(paper_quote_provider):
            raise TypeError("INVALID_PAPER_QUOTE_PROVIDER")
        self.paper=PaperTradingSessionManager(
            paper_session_path,paper_day_ledger_path,ftmo_config_path,
            clock=paper_clock
        )
        if paper_quote_provider is not None:
            self.paper._quote_provider=paper_quote_provider
        self.paper_broker_ledger_path=paper_broker_ledger_path

    def submit_order(self, mode, trade_dict, regime_report, genome):
        if mode != "PAPER":
            return self._submit_original(
                mode,trade_dict,regime_report,genome
            )

        try:
            identity = json.dumps(
                [trade_dict,regime_report,genome],
                sort_keys=True,allow_nan=False
            )
        except (ValueError,TypeError):
            return {
                "decision":"BLOCK_INVALID_ORDER_PAYLOAD",
                "production":"BLOCKED"
            }

        fingerprint = hashlib.sha256(identity.encode()).hexdigest()

        return self.paper.execute_atomic(
            trade_dict.get("order_id"),
            fingerprint,
            trade_dict,
            lambda payload: self._submit_original(
                mode,payload,regime_report,genome
            )
        )

    def mark_position(self, mode, order_id):
        """Mark an open PAPER position through the authoritative SQLite session."""
        if mode != "PAPER":
            return {
                "decision": "BLOCK_NON_PAPER_POSITION_MANAGEMENT",
                "production": "BLOCKED",
                "live": "FORBIDDEN",
            }
        return self.paper.mark_position(order_id)

    def settle_position(self, mode, order_id):
        """Settle an open PAPER position using the session's verified quote source."""
        if mode != "PAPER":
            return {
                "decision": "BLOCK_NON_PAPER_POSITION_MANAGEMENT",
                "production": "BLOCKED",
                "live": "FORBIDDEN",
            }
        return self.paper.settle_position(order_id)

    def _submit_original(self, mode, trade_dict, regime_report, genome):
        def record(event,path):
            if mode == "PAPER":
                return self.paper._ledger(event)
            return write_execution_ledger(event,path)

        if mode in LIVE_MODE_TO_ACTION:
            lock=institutional_live_lock(LIVE_MODE_TO_ACTION[mode],{"mode":mode,"trade":trade_dict})
            return record({"mode":mode,"decision":lock["decision"],"live_lock":lock,"production":"BLOCKED","edge_claim":"NONE"},self.ledger_path)

        if mode not in ALLOWED_MODES:
            return record({"mode":mode,"decision":"BLOCKED_UNKNOWN_EXECUTION_MODE","production":"BLOCKED","edge_claim":"NONE"},self.ledger_path)

        if not self.ftmo or not self.ftmo_config_valid.get("valid"):
            return record({"mode":mode,"decision":"BLOCKED_INVALID_FTMO_CONFIG","ftmo_config_validation":self.ftmo_config_valid,"production":"BLOCKED","edge_claim":"NONE"},self.ledger_path)

        session_check=self.paper.pre_trade_check(trade_dict.get("risk_amount",0),trade_dict.get("open_risk",0))
        if mode=="PAPER" and not session_check["allowed"]:
            return record({"mode":mode,"decision":"BLOCKED_PAPER_SESSION","session_check":session_check,"production":"BLOCKED","edge_claim":"NONE"},self.ledger_path)

        trade=TradeIntent(mode="FTMO_EVALUATION_SIMULATION_MODE",symbol=trade_dict["symbol"],strategy_id=trade_dict["strategy_id"],regime=regime_report.get("regime","UNDEFINED"),entry=trade_dict["entry"],stop=trade_dict.get("stop"),target=trade_dict["target"],risk_amount=trade_dict["risk_amount"],open_risk=trade_dict.get("open_risk",0),daily_pnl=trade_dict.get("daily_pnl",0),total_pnl=trade_dict.get("total_pnl",0),daily_trades=trade_dict.get("daily_trades",0),loss_streak=trade_dict.get("loss_streak",0),session_allowed=trade_dict.get("session_allowed",True),news_blocked=trade_dict.get("news_blocked",False))

        rule_audit=audit_rule_application(trade_dict,self.ftmo_ruleset)
        checks=[]
        ok,reason=self.risk.validate(trade); checks.append({"layer":"RISK","ok":ok,"reason":reason})
        fok,freason=self.ftmo.validate(trade); checks.append({"layer":"FTMO_RULESET","ok":fok and rule_audit["decision"]=="ALLOW_FTMO_SIMULATION","reason":freason,"config_hash":self.ftmo_config_valid.get("hash")})
        rok,rreason=require_defined_regime(regime_report); checks.append({"layer":"REGIME","ok":rok,"reason":rreason})
        adv=self.adv.review_trade(trade_dict,regime_report,genome); checks.append({"layer":"ADVERSARIAL","ok":adv["adversarial_passed"],"reason":adv["decision"]})
        checks.append({"layer":"PAPER_SESSION","ok":session_check["allowed"] if mode=="PAPER" else True,"reason":session_check["decision"]})

        allowed=all(c["ok"] for c in checks)
        paper_broker=None
        if allowed and mode=="PAPER":
            paper_order={"symbol":trade.symbol,"side":trade_dict.get("side","BUY"),"entry":trade.entry,"stop":trade.stop,"target":trade.target,"risk_amount":trade.risk_amount,"strategy_id":trade.strategy_id}
            paper_broker=paper_route_order(paper_order,ledger_path=self.paper_broker_ledger_path,ftmo_config_path=self.paper.ftmo_config_path,event_sink=self.paper._ledger)

        if allowed and mode=="PAPER":
            allowed = (
                isinstance(paper_broker, dict)
                and paper_broker.get("decision") == "PAPER_ORDER_ACCEPTED"
                and paper_broker.get("order_status") == "PAPER_FILLED_SIMULATED"
                and paper_broker.get("fill", {}).get("filled") is True
            )
            checks.append({
                "layer": "PAPER_BROKER",
                "ok": allowed,
                "reason": paper_broker.get("decision", "INVALID_BROKER_RESPONSE")
                    if isinstance(paper_broker, dict)
                    else "INVALID_BROKER_RESPONSE"
            })

        return record({"mode":mode,"symbol":trade.symbol,"strategy_id":trade.strategy_id,"genome_id":genome.get("genome_id"),"regime":regime_report.get("regime"),"ftmo_config_version":self.ftmo_ruleset.get("version"),"ftmo_config_hash":self.ftmo_config_valid.get("hash"),"checks":checks,"paper_broker":paper_broker,"decision":"ACCEPT_SIMULATED_ORDER" if allowed else "REJECT_ORDER","order_status":"SIMULATED_ACCEPTED" if allowed else "SIMULATED_REJECTED","production":"BLOCKED","real_broker_routing":"DISABLED","edge_claim":"NONE"},self.ledger_path)

def broker_contracts():
    return {"MT5":{"status":"CONTRACT_PLACEHOLDER_DISABLED_FOR_REAL_EXECUTION","allowed_modes":["PAPER","REPLAY","MICRO_SIM"]},"PROFIT":{"status":"CONTRACT_PLACEHOLDER_DISABLED_FOR_REAL_EXECUTION","allowed_modes":["PAPER","REPLAY","MICRO_SIM"]},"production":"BLOCKED"}

