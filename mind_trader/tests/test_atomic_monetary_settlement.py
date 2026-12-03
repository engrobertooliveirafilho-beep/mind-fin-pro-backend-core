import json
from datetime import datetime, UTC, timedelta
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
    # Controlled unit-test provider, not historical market evidence.
    base = datetime(2026,12,1,12,tzinfo=UTC)
    state = {"now":base, "mid":1.11}
    def reopen():
        manager = PaperTradingSessionManager(tmp_path/"session.json", tmp_path/"audit.jsonl",
            p, clock=lambda: state["now"])
        def quote(symbol, target):
            assert symbol == "EURUSD"
            mid = state["mid"]
            return dict(symbol=symbol,bid=mid-0.0001,ask=mid+0.0001,
                        quote_epoch_ms=target-1,age_ms=1,paper_only=True)
        manager._quote_provider = quote
        manager._test_state = state
        return manager
    s = reopen()
    assert s.open_session()["decision"] == "SESSION_OPENED"
    return s, reopen

def open_position(s, side, order_id="order-1"):
    trade = dict(symbol="EURUSD", side=side, entry=1.1,
                 stop=1.09 if side=="BUY" else 1.11,
                 target=1.12 if side=="BUY" else 1.08,
                 volume_lots=0.1, risk_amount=200)
    def execute(payload):
        return dict(decision="ACCEPT_SIMULATED_ORDER", ts=s._timestamp(),
                    paper_broker=dict(fill=simulate_fill(payload,0.0002,0.0001,1.0)))
    result = s.execute_atomic(order_id,"fingerprint",trade,execute)
    assert result["decision"] == "ACCEPT_SIMULATED_ORDER"
    assert "monetary_contract" in result
    s._test_state["now"] += timedelta(seconds=1)

@pytest.mark.parametrize("side,price", [("BUY",1.11),("SELL",1.09)])
def test_costs_restart_idempotence(session,side,price):
    s,reopen = session
    open_position(s,side)
    s = reopen()
    assert s.exposure_summary()["active_orders"] == 1
    s._test_state["mid"] = price
    result = s.settle_position("order-1")
    assert result["decision"] == "POSITION_SETTLED"
    assert result["pnl"] == pytest.approx(94.0)
    assert result["commission"] == "2.0"
    s = reopen()
    assert s.exposure_summary()["active_orders"] == 0
    assert s.daily_summary()["daily_pnl"] == pytest.approx(94.0)
    assert s.settle_position("order-1")["duplicate"] is True
    assert s.settle_position("order-1",price+0.001)["decision"] == "BLOCK_ARBITRARY_PRICE"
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
        s.settle_position("order-1")
    s = reopen()
    assert s.exposure_summary()["active_orders"] == 1
    assert s.daily_summary()["daily_pnl"] == 0
    assert s.settle_position("order-1")["decision"] == "POSITION_SETTLED"


def test_multi_position_equity(session):
    s,reopen = session
    open_position(s,"BUY","long")
    open_position(s,"SELL","short")
    assert s.mark_position("long")["decision"] == "POSITION_MARKED"
    assert s.mark_position("short")["decision"] == "POSITION_MARKED"
    s = reopen()
    summary = s.daily_summary()
    assert summary["floating_pnl"] == pytest.approx(-12)
    assert summary["floating_loss"] == pytest.approx(106)
    assert summary["equity_complete"] is True
    exposure = s.exposure_summary()
    assert exposure["active_orders"] == 2
    assert exposure["open_risk"] == 400
    assert exposure["gross_notional"] == pytest.approx(22200)
    assert s.pre_trade_check(4500,400)["decision"] == "BLOCK_DAILY_LOSS_LIMIT"
    assert s.settle_position("long")["pnl"] == pytest.approx(94)
    summary = s.daily_summary()
    assert summary["floating_pnl"] == pytest.approx(-106)
    assert summary["total_equity_pnl"] == pytest.approx(-12)
    assert s.exposure_summary()["open_risk"] == 200
    assert s.settle_position("short")["pnl"] == pytest.approx(-106)
    summary = reopen().daily_summary()
    assert summary["floating_pnl"] == 0
    assert summary["total_equity_pnl"] == pytest.approx(-12)
    assert reopen().exposure_summary()["active_orders"] == 0

def test_mark_rollback_and_invalid_input(session,monkeypatch):
    s,reopen = session
    open_position(s,"BUY")
    before = s.daily_summary()["floating_pnl"]
    assert s.mark_position("order-1",float("nan"))["decision"] == "BLOCK_ARBITRARY_PRICE"
    original = s._ledger
    def fail(event):
        if event["type"] == "POSITION_MARK":
            raise RuntimeError("mark rollback")
        return original(event)
    monkeypatch.setattr(s,"_ledger",fail)
    with pytest.raises(RuntimeError,match="mark rollback"):
        s.mark_position("order-1")
    assert reopen().daily_summary()["floating_pnl"] == before


def gateway_session(tmp_path):
    from mind_trader.app.execution.gateway import ExecutionGateway

    cfg = default_ftmo_config()
    cfg.update(spread=0.0002, slippage=0.0001, commission=1.0)
    config_path = tmp_path / "gateway_ftmo.json"
    config_path.write_text(json.dumps(cfg))

    state = {"mid": 1.11, "now": datetime(2026, 12, 1, 12, tzinfo=UTC)}

    def clock():
        return state["now"]

    def quote(symbol, target):
        assert symbol == "EURUSD"
        return dict(
            symbol=symbol,
            bid=state["mid"] - 0.0001,
            ask=state["mid"] + 0.0001,
            quote_epoch_ms=target - 1,
            age_ms=1,
            paper_only=True,
        )

    gateway = ExecutionGateway(
        ledger_path=tmp_path / "gateway_execution.jsonl",
        ftmo_config_path=config_path,
        paper_session_path=tmp_path / "gateway_session.json",
        paper_day_ledger_path=tmp_path / "gateway_day.jsonl",
        paper_broker_ledger_path=tmp_path / "gateway_broker.jsonl",
        paper_clock=clock,
        paper_quote_provider=quote,
    )
    assert gateway.paper.open_session()["decision"] == "SESSION_OPENED"

    def simulated_submit(mode, payload, regime_report, genome):
        return dict(
            decision="ACCEPT_SIMULATED_ORDER",
            ts=gateway.paper._timestamp(),
            paper_broker=dict(
                fill=simulate_fill(
                    payload, cfg["spread"], cfg["slippage"], cfg["commission"]
                )
            ),
        )

    gateway._submit_original = simulated_submit
    return gateway, state, cfg


def test_gateway_owns_complete_paper_position_lifecycle(tmp_path):
    gateway, state, _ = gateway_session(tmp_path)
    trade = dict(
        order_id="gateway-order-1",
        symbol="EURUSD",
        side="BUY",
        entry=1.1,
        stop=1.09,
        target=1.12,
        risk_amount=200,
        volume_lots=0.1,
        strategy_id="TEST_SPECIALIST",
    )

    opened = gateway.submit_order(
        "PAPER", trade, {"regime": "TREND"}, {"genome_id": "TEST_GENOME"}
    )
    assert opened["decision"] == "ACCEPT_SIMULATED_ORDER"
    assert "monetary_contract" in opened
    state["now"] += timedelta(seconds=1)
    assert gateway.mark_position("PAPER", "gateway-order-1")["decision"] == "POSITION_MARKED"

    state["now"] += timedelta(seconds=1)
    state["mid"] = 1.11
    settled = gateway.settle_position("PAPER", "gateway-order-1")
    assert settled["decision"] == "POSITION_SETTLED"
    assert settled["monetary_authority_verified"] is False
    assert gateway.paper.exposure_summary()["active_orders"] == 0
    assert gateway.paper.daily_summary()["daily_pnl"] == pytest.approx(settled["pnl"])
    assert gateway.settle_position("PAPER", "gateway-order-1")["duplicate"] is True


def test_gateway_blocks_non_paper_position_lifecycle(tmp_path):
    gateway, _, _ = gateway_session(tmp_path)
    assert gateway.mark_position("LIVE", "missing")["decision"] == "BLOCK_NON_PAPER_POSITION_MANAGEMENT"
    assert gateway.settle_position("FTMO_REAL", "missing")["decision"] == "BLOCK_NON_PAPER_POSITION_MANAGEMENT"
    assert gateway.paper.exposure_summary()["active_orders"] == 0
