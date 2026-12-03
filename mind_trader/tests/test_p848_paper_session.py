from pathlib import Path
from mind_trader.app.execution.paper_session import PaperTradingSessionManager
import json
import hashlib
from mind_trader.app.risk.ftmo_ruleset import default_ftmo_config, save_default_ftmo_config

def mgr(tmp_path):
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
    return PaperTradingSessionManager(str(tmp_path/"session.json"),str(tmp_path/"ledger.jsonl"),str(cfg))

def test_open_session_requires_valid_config(tmp_path):
    m=PaperTradingSessionManager(str(tmp_path/"s.json"),str(tmp_path/"l.jsonl"),str(tmp_path/"missing.json"))
    r=m.open_session()
    assert r["decision"]=="BLOCK_SESSION_INVALID_FTMO_CONFIG"

def test_open_and_close_session(tmp_path):
    m=mgr(tmp_path)
    assert m.open_session()["decision"]=="SESSION_OPENED"
    assert m.close_session()["decision"]=="SESSION_CLOSED"

def test_pre_trade_blocks_without_session(tmp_path):
    m=mgr(tmp_path)
    r=m.pre_trade_check(100)
    assert r["decision"]=="BLOCK_NO_SESSION"

def test_pre_trade_allows_open_session(tmp_path):
    m=mgr(tmp_path)
    m.open_session()
    r=m.pre_trade_check(100)
    assert r["allowed"] is True
    assert r["decision"]=="ALLOW_PAPER_TRADE"

def test_trade_result_updates_summary(tmp_path):
    m=mgr(tmp_path)
    m.open_session()
    m.record_trade_result(-50)
    s=m.daily_summary()
    assert s["daily_pnl"]==-50
    assert s["trades"]==1
    assert s["loss_streak"]==1
    assert s["production"]=="BLOCKED"

def test_blocks_after_close(tmp_path):
    m=mgr(tmp_path)
    m.open_session()
    m.close_session()
    r=m.pre_trade_check(100)
    assert r["decision"]=="BLOCK_SESSION_CLOSED"

def test_blocks_daily_loss_limit(tmp_path):
    m=mgr(tmp_path)
    m.open_session()
    r=m.pre_trade_check(6000)
    assert r["decision"]=="BLOCK_DAILY_LOSS_LIMIT"

def test_ledger_written(tmp_path):
    m=mgr(tmp_path)
    m.open_session()
    assert Path(tmp_path/"ledger.jsonl").exists()

def test_paper_session_blocks_unverified_default_template(tmp_path):
    cfg=tmp_path/"ftmo-template.json"
    save_default_ftmo_config(str(cfg))
    manager=PaperTradingSessionManager(str(tmp_path/"template-session.json"),str(tmp_path/"template-ledger.jsonl"),str(cfg))
    result=manager.open_session()
    assert result["decision"] == "BLOCK_SESSION_INVALID_FTMO_CONFIG"
    assert result["validation"]["reason"] == "FTMO_RULESET_NOT_VERIFIED"
