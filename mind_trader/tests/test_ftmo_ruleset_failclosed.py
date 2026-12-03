import json
from pathlib import Path
import sys
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from mind_trader.app.risk.ftmo_ruleset import (
    default_ftmo_config, validate_ftmo_config, audit_rule_application,
    config_hash,
)

def verified_config():
    c = default_ftmo_config()
    c.update(
        rules_verified=True, rules_source="TEST FIXTURE ONLY: official rules schema",
        rules_verified_at="2026-12-03T09:00:00Z", rules_evidence_sha256="a"*64,
        costs_verified=True, costs_source="TEST FIXTURE ONLY: broker cost schema",
        costs_verified_at="2026-12-03T10:00:00Z", costs_evidence_sha256="b"*64,
    )
    return c

def trade():
    return {"symbol":"EURUSD","daily_trades":1,"daily_pnl":-100.0,
            "total_pnl":-250.0,"risk_amount":50.0,"stop":1.0800}

def test_template_is_not_certifiable_without_verified_rules():
    r = validate_ftmo_config(default_ftmo_config())
    assert not r["valid"] and r["reason"] == "FTMO_RULESET_NOT_VERIFIED"

def test_valid_config_and_hash():
    c = verified_config()
    r = validate_ftmo_config(c)
    assert r["valid"] and len(r["hash"]) == 64
    assert config_hash(c) == r["hash"]

@pytest.mark.parametrize("value", [True, False])
def test_boolean_is_not_numeric_account_size(value):
    c = verified_config(); c["account_size"] = value
    assert validate_ftmo_config(c)["reason"] == "TYPE_OR_FINITE_ERRORS"

@pytest.mark.parametrize("value", [float("nan"), float("inf"), -float("inf")])
def test_nonfinite_config_numbers_block(value):
    c = verified_config(); c["commission"] = value
    assert validate_ftmo_config(c)["reason"] == "TYPE_OR_FINITE_ERRORS"

def test_negative_spread_blocks():
    c = verified_config(); c["spread"] = -0.1
    assert validate_ftmo_config(c)["reason"] == "INVALID_COSTS"

def test_missing_cost_source_blocks():
    c = verified_config(); c["costs_source"] = ""
    assert validate_ftmo_config(c)["reason"] == "COST_SOURCE_MISSING"

def test_naive_cost_timestamp_blocks():
    c = verified_config(); c["costs_verified_at"] = "2026-12-03T10:00:00"
    assert validate_ftmo_config(c)["reason"] == "COST_TIMESTAMP_NOT_TIMEZONE_AWARE"

def test_allow_deny_symbol_conflict_blocks():
    c = verified_config(); c["restricted_symbols"] = ["EURUSD"]
    assert validate_ftmo_config(c)["reason"] == "SYMBOL_ALLOW_DENY_CONFLICT"

def test_duplicate_symbols_block():
    c = verified_config(); c["allowed_symbols"] = ["EURUSD","EURUSD"]
    assert validate_ftmo_config(c)["reason"] == "DUPLICATE_LIST_VALUE"

def test_bad_session_blocks():
    c = verified_config(); c["allowed_sessions"] = ["25:90-17:00"]
    assert validate_ftmo_config(c)["reason"] == "INVALID_ALLOWED_SESSIONS"

def test_audit_allows_only_verified_config_and_valid_trade(tmp_path):
    r = audit_rule_application(trade(), verified_config(), str(tmp_path/"audit.json"))
    assert r["decision"] == "ALLOW_FTMO_SIMULATION"
    assert json.loads((tmp_path/"audit.json").read_text())["decision"] == r["decision"]

@pytest.mark.parametrize("bad", [float("nan"), float("inf"), True, "50"])
def test_invalid_trade_risk_blocks(tmp_path, bad):
    t = trade(); t["risk_amount"] = bad
    r = audit_rule_application(t, verified_config(), str(tmp_path/"audit.json"))
    assert r["decision"] == "BLOCK_FTMO_SIMULATION"

def test_negative_risk_blocks(tmp_path):
    t = trade(); t["risk_amount"] = -1
    assert audit_rule_application(t, verified_config(), str(tmp_path/"audit.json"))["decision"] == "BLOCK_FTMO_SIMULATION"

def test_bool_trade_count_blocks(tmp_path):
    t = trade(); t["daily_trades"] = True
    assert audit_rule_application(t, verified_config(), str(tmp_path/"audit.json"))["decision"] == "BLOCK_FTMO_SIMULATION"

def test_invalid_config_never_allows_trade(tmp_path):
    r = audit_rule_application(trade(), default_ftmo_config(), str(tmp_path/"audit.json"))
    assert r["decision"] == "BLOCK_FTMO_SIMULATION"
    assert r["checks"] == {"config_valid": False}

def test_verified_rules_without_verified_costs_still_block():
    c = default_ftmo_config()
    c.update(rules_verified=True, rules_source="TEST FIXTURE ONLY",
             rules_verified_at="2026-12-03T09:00:00Z", rules_evidence_sha256="a"*64)
    assert validate_ftmo_config(c)["reason"] == "COST_MODEL_NOT_VERIFIED"

def test_invalid_rules_evidence_hash_blocks():
    c = verified_config(); c["rules_evidence_sha256"] = "not-a-hash"
    assert validate_ftmo_config(c)["reason"] == "RULE_EVIDENCE_SHA256_INVALID"

def test_invalid_cost_evidence_hash_blocks():
    c = verified_config(); c["costs_evidence_sha256"] = "not-a-hash"
    assert validate_ftmo_config(c)["reason"] == "COST_EVIDENCE_SHA256_INVALID"
