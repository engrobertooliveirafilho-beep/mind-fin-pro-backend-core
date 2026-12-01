import json
from datetime import datetime, UTC
import pytest
from mind_trader.app.execution.paper_session import PaperTradingSessionManager
from mind_trader.app.execution.paper_fill_model import simulate_fill
from mind_trader.app.risk.ftmo_ruleset import default_ftmo_config

@pytest.fixture
def session(tmp_path):
    cfg = default_ftmo_config()
    cfg.update(spread=0.0002, slippage=0.0001, commission=1.0)
    p = tmp_path / "config.json"
    p.write_text(json.dumps(cfg))
    def reopen():
        return PaperTradingSessionManager(tmp_path/"session.json", tmp_path/"audit.jsonl",
            p, clock=lambda: datetime(2026,12,1,12,tzinfo=UTC))
    s = reopen()
    assert s.open_session()["decision"] == "SESSION_OPENED"
    return s, reopen

def open_position(s, side):
    trade = dict(symbol="EURUSD", side=side, entry=1.1,
                 stop=1.09 if side=="BUY" else 1.11,
                 target=1.12 if side=="BUY" else 1.08,
                 volume_lots=0.1, risk_amount=200)
    def execute(payload):
        return dict(decision="ACCEPT_SIMULATED_ORDER", ts=s._timestamp(),
                    paper_broker=dict(fill=simulate_fill(payload,0.0002,0.0001,1.0)))
    result = s.execute_atomic("order-1","fingerprint",trade,execute)
    assert result["decision"] == "ACCEPT_SIMULATED_ORDER"
    assert "monetary_contract" in result

@pytest.mark.parametrize("side,price", [("BUY",1.11),("SELL",1.09)])
def test_costs_restart_idempotence(session,side,price):
    s,reopen = session
    open_position(s,side)
    s = reopen()
    assert s.exposure_summary()["active_orders"] == 1
    result = s.settle_position("order-1",price)
    assert result["decision"] == "POSITION_SETTLED"
    assert result["pnl"] == pytest.approx(94.0)
    assert result["commission"] == "2.0"
    s = reopen()
    assert s.exposure_summary()["active_orders"] == 0
    assert s.daily_summary()["daily_pnl"] == pytest.approx(94.0)
    assert s.settle_position("order-1",price)["duplicate"] is True
    assert s.settle_position("order-1",price+0.001)["decision"] == "SETTLEMENT_CONFLICT"
    assert s.daily_summary()["daily_pnl"] == pytest.approx(94.0)

def test_settlement_rollback(session,monkeypatch):
    s,reopen = session
    open_position(s,"BUY")
    original = s._ledger
    def fail(event):
        if event["type"] == "POSITION_SETTLED":
            raise RuntimeError("injected failure")
        return original(event)
    monkeypatch.setattr(s,"_ledger",fail)
    with pytest.raises(RuntimeError,match="injected failure"):
        s.settle_position("order-1",1.11)
    s = reopen()
    assert s.exposure_summary()["active_orders"] == 1
    assert s.daily_summary()["daily_pnl"] == 0
    assert s.settle_position("order-1",1.11)["decision"] == "POSITION_SETTLED"
