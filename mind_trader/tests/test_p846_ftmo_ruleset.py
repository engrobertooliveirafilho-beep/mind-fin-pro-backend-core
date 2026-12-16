from pathlib import Path
import hashlib
from mind_trader.app.engines.core import FTMOGuardian, FTMOConfig, TradeIntent
from mind_trader.app.risk.ftmo_ruleset import default_ftmo_config, validate_ftmo_config, save_default_ftmo_config, load_ftmo_config, audit_rule_application

def _synthetic_verified_config():
    # Test-only metadata. It confers no authority on a real account.
    config = default_ftmo_config()
    config.update({
        "rules_verified": True,
        "rules_source": "TEST_ONLY_SYNTHETIC_RULES",
        "rules_verified_at": "2026-01-01T00:00:00+00:00",
        "rules_evidence_sha256": hashlib.sha256(b"synthetic rules fixture").hexdigest(),
        "costs_verified": True,
        "costs_source": "TEST_ONLY_SYNTHETIC_COSTS",
        "costs_verified_at": "2026-01-01T00:00:00+00:00",
        "costs_evidence_sha256": hashlib.sha256(b"synthetic costs fixture").hexdigest(),
    })
    return config


def test_default_config_requires_verified_sources():
    result = validate_ftmo_config(default_ftmo_config())
    assert result["valid"] is False
    assert result["reason"] == "FTMO_RULESET_NOT_VERIFIED"


def test_synthetic_verified_config_valid():
    r=validate_ftmo_config(_synthetic_verified_config())
    assert r["valid"] is True
    assert r["reason"]=="FTMO_CONFIG_OK"
    assert len(r["hash"])==64

def test_missing_field_invalid():
    c=default_ftmo_config()
    c.pop("account_size")
    r=validate_ftmo_config(c)
    assert r["valid"] is False
    assert r["reason"]=="MISSING_FIELDS"

def test_invalid_loss_limits_blocked():
    c=default_ftmo_config()
    c["max_daily_loss"]=20000
    c["max_total_loss"]=10000
    r=validate_ftmo_config(c)
    assert r["reason"]=="DAILY_LOSS_GT_TOTAL_LOSS"

def test_save_and_load_config(tmp_path):
    p=tmp_path/"ftmo.json"
    save_default_ftmo_config(str(p))
    cfg,val=load_ftmo_config(str(p))
    assert val["valid"] is False
    assert val["reason"]=="FTMO_RULESET_NOT_VERIFIED"
    assert cfg["version"]=="P8.46_FTMO_RULESET_V1"

def test_missing_config_file_blocks(tmp_path):
    cfg,val=load_ftmo_config(str(tmp_path/"missing.json"))
    assert cfg is None
    assert val["reason"]=="CONFIG_FILE_NOT_FOUND"

def test_audit_rule_application_allows_valid_simulation(tmp_path):
    trade={"symbol":"WIN","daily_trades":1,"daily_pnl":0,"total_pnl":0,"risk_amount":500,"stop":98}
    r=audit_rule_application(trade,_synthetic_verified_config(),str(tmp_path/"audit.json"))
    assert r["decision"]=="ALLOW_FTMO_SIMULATION"
    assert r["production"]=="BLOCKED"

def test_audit_offsets_realized_profit_in_daily_and_total_loss(tmp_path):
    trade={"symbol":"WIN","daily_trades":1,"daily_pnl":1000,"total_pnl":1000,
           "open_risk":0,"risk_amount":4500,"stop":98}
    r=audit_rule_application(trade,_synthetic_verified_config(),str(tmp_path/"audit.json"))
    assert r["decision"]=="ALLOW_FTMO_SIMULATION"
    intent=TradeIntent("PAPER","WIN","S1","TREND_UP",100,98,104,4500,0,1000,1000,1,0)
    assert FTMOGuardian(FTMOConfig()).validate(intent)[0] is True


def test_ftmo_guardian_blocks_projected_daily_loss_after_losses():
    intent=TradeIntent("PAPER","WIN","S1","TREND_UP",100,98,104,4500,0,-1000,-1000,1,0)
    allowed,reasons=FTMOGuardian(FTMOConfig()).validate(intent)
    assert allowed is False
    assert "DAILY_LOSS_LIMIT_RISK" in reasons


def test_ftmo_guardian_rejects_nonfinite_risk():
    intent=TradeIntent("PAPER","WIN","S1","TREND_UP",100,98,104,float("nan"),0,0,0,1,0)
    assert FTMOGuardian(FTMOConfig()).validate(intent)[0] is False


def test_audit_rule_application_blocks_invalid_trade(tmp_path):
    trade={"symbol":"BTC","daily_trades":99,"daily_pnl":-4900,"total_pnl":0,"risk_amount":500,"stop":None}
    r=audit_rule_application(trade,_synthetic_verified_config(),str(tmp_path/"audit.json"))
    assert r["decision"]=="BLOCK_FTMO_SIMULATION"
    assert r["checks"]["trade_valid"] is False
    assert r["edge_claim"]=="NONE"


def test_audit_blocks_projected_loss_after_realized_losses(tmp_path):
    trade = {"symbol": "WIN", "daily_trades": 1, "daily_pnl": -1000,
             "total_pnl": -1000, "risk_amount": 4500, "stop": 98}
    result = audit_rule_application(trade, _synthetic_verified_config(), str(tmp_path / "audit.json"))
    assert result["decision"] == "BLOCK_FTMO_SIMULATION"
    assert result["checks"]["risk_inside_daily_limit"] is False
    assert result["checks"]["risk_inside_total_limit"] is True
