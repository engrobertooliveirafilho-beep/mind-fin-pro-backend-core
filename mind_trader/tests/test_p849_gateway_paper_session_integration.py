from pathlib import Path
from mind_trader.app.execution.gateway import ExecutionGateway
import json
import hashlib
from mind_trader.app.risk.ftmo_ruleset import default_ftmo_config

def trade():
    return {"symbol":"WIN","strategy_id":"S1","entry":100,"stop":98,"target":104,"risk_amount":500,"open_risk":0,"daily_pnl":0,"total_pnl":0,"daily_trades":1,"loss_streak":0}

def regime():
    return {"regime":"TREND_UP","normalized_atr":0.005,"trade_allowed":True}

def genome():
    return {"genome_id":"g1","regime":"TREND_UP","edge_claim":"NONE"}

def gateway(tmp_path):
    cfg=tmp_path/"ftmo.json"
    config=default_ftmo_config()
    rules_path=tmp_path/"rules-test-fixture.txt"
    costs_path=tmp_path/"costs-test-fixture.txt"
    rules_bytes=b"TEST FIXTURE ONLY: official rules evidence bytes"
    costs_bytes=b"TEST FIXTURE ONLY: broker costs evidence bytes"
    rules_path.write_bytes(rules_bytes)
    costs_path.write_bytes(costs_bytes)
    config.update(
        rules_verified=True, rules_source="TEST FIXTURE ONLY",
        rules_verified_at="2026-12-03T09:00:00Z",
        rules_evidence_sha256=hashlib.sha256(rules_bytes).hexdigest(),
        rules_evidence_path=str(rules_path),
        costs_verified=True, costs_source="TEST FIXTURE ONLY",
        costs_verified_at="2026-12-03T10:00:00Z",
        costs_evidence_sha256=hashlib.sha256(costs_bytes).hexdigest(),
        costs_evidence_path=str(costs_path),
    )
    cfg.write_text(json.dumps(config), encoding="utf-8")
    g=ExecutionGateway(str(tmp_path/"exec.jsonl"),str(cfg),str(tmp_path/"session.json"),str(tmp_path/"day.jsonl"))
    return g

def test_gateway_blocks_paper_without_open_session(tmp_path):
    g=gateway(tmp_path)
    r=g.submit_order("PAPER",trade(),regime(),genome())
    assert r["decision"]=="BLOCKED_PAPER_SESSION"
    assert r["production"]=="BLOCKED"

def test_gateway_accepts_paper_with_open_session(tmp_path):
    g=gateway(tmp_path)
    g.paper.open_session()
    r=g.submit_order("PAPER",trade(),regime(),genome())
    assert r["decision"]=="ACCEPT_SIMULATED_ORDER"
    assert any(c["layer"]=="PAPER_SESSION" for c in r["checks"])

def test_gateway_blocks_paper_after_session_closed(tmp_path):
    g=gateway(tmp_path)
    g.paper.open_session()
    g.paper.close_session()
    r=g.submit_order("PAPER",trade(),regime(),genome())
    assert r["decision"]=="BLOCKED_PAPER_SESSION"
    assert r["session_check"]["decision"]=="BLOCK_SESSION_CLOSED"

def test_gateway_replay_does_not_require_paper_session(tmp_path):
    g=gateway(tmp_path)
    r=g.submit_order("REPLAY",trade(),regime(),genome())
    assert r["decision"]=="ACCEPT_SIMULATED_ORDER"

def test_gateway_paper_daily_loss_blocks(tmp_path):
    g=gateway(tmp_path)
    g.paper.open_session()
    t=trade(); t["risk_amount"]=6000
    r=g.submit_order("PAPER",t,regime(),genome())
    assert r["decision"]=="BLOCKED_PAPER_SESSION"
    assert r["session_check"]["decision"]=="BLOCK_DAILY_LOSS_LIMIT"

def test_gateway_blocks_nonpositive_or_nonfinite_risk_amount(tmp_path):
    g=gateway(tmp_path)
    g.paper.open_session()
    for amount in (0, -1, True, float("nan"), float("inf")):
        invalid_trade=trade()
        invalid_trade["risk_amount"]=amount
        r=g.submit_order("PAPER",invalid_trade,regime(),genome())
        assert r["decision"] == "BLOCKED_PAPER_SESSION"
        assert r["session_check"]["allowed"] is False
        assert r["session_check"]["decision"] == "BLOCK_INVALID_RISK_AMOUNT"


def test_record_trade_result_rejects_nonfinite_pnl_without_mutation(tmp_path):
    g=gateway(tmp_path)
    g.paper.open_session()
    before=g.paper.daily_summary()
    for pnl in (float("nan"), float("inf"), True):
        r=g.paper.record_trade_result(pnl)
        assert r["decision"] == "BLOCK_INVALID_TRADE_PNL"
    after=g.paper.daily_summary()
    assert after["trades"] == before["trades"] == 0
    assert after["daily_pnl"] == before["daily_pnl"] == 0.0


def test_paper_session_audit_ledger_remains_valid_jsonl(tmp_path):
    g=gateway(tmp_path)
    g.paper.open_session()
    assert g.paper.record_trade_result(25.0)["decision"] == "TRADE_RECORDED"
    lines=(tmp_path/"day.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(lines) == 2
    import json
    assert [json.loads(line)["type"] for line in lines] == ["SESSION_OPENED", "TRADE_RESULT"]

def test_gateway_replay_blocks_nonfinite_risk_amount(tmp_path):
    g=gateway(tmp_path)
    for amount in (0, -1, True, float("nan"), float("inf")):
        invalid_trade=trade()
        invalid_trade["risk_amount"]=amount
        r=g.submit_order("REPLAY",invalid_trade,regime(),genome())
        assert r["decision"] == "REJECT_ORDER"
        risk_check=next(check for check in r["checks"] if check["layer"] == "RISK")
        assert risk_check["ok"] is False
        assert risk_check["reason"] == "INVALID_RISK_AMOUNT"
