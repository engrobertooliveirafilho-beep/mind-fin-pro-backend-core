from __future__ import annotations

import hashlib
import json
import math
import os
import re
from collections.abc import Mapping
from datetime import datetime
from pathlib import Path

REQUIRED_FIELDS = {
    "version": str,
    "account_size": (int, float),
    "profit_target": (int, float),
    "max_daily_loss": (int, float),
    "max_total_loss": (int, float),
    "minimum_trading_days": int,
    "max_position_size": (int, float),
    "max_daily_trades": int,
    "allowed_symbols": list,
    "restricted_symbols": list,
    "allowed_sessions": list,
    "restricted_news_events": bool,
    "commission": (int, float),
    "spread": (int, float),
    "slippage": (int, float),
    "leverage": int,
    "platform": str,
    "challenge_type": str,
    "phase": str,
}

COST_PROVENANCE_FIELDS = ("costs_verified", "costs_source", "costs_verified_at", "costs_evidence_sha256", "costs_evidence_path")
RULE_PROVENANCE_FIELDS = ("rules_verified", "rules_source", "rules_verified_at", "rules_evidence_sha256", "rules_evidence_path")
INTEGER_FIELDS = ("minimum_trading_days", "max_daily_trades", "leverage")
POSITIVE_NUMERIC_FIELDS = (
    "account_size", "profit_target", "max_daily_loss", "max_total_loss",
    "max_position_size",
)
COST_FIELDS = ("commission", "spread", "slippage")


def default_ftmo_config():
    # Template only. It is intentionally NOT certifiable until real costs
    # are sourced, timestamped and explicitly verified.
    return {
        "version": "P8.46_FTMO_RULESET_V1",
        "account_size": 100000,
        "profit_target": 10000,
        "max_daily_loss": 5000,
        "max_total_loss": 10000,
        "minimum_trading_days": 4,
        "max_position_size": 1.0,
        "max_daily_trades": 5,
        "allowed_symbols": ["WIN", "WDO", "EURUSD", "XAUUSD"],
        "restricted_symbols": [],
        "allowed_sessions": ["09:00-17:00"],
        "restricted_news_events": True,
        "commission": 0.0,
        "spread": 0.0,
        "slippage": 0.0,
        "leverage": 100,
        "platform": "MT5",
        "challenge_type": "evaluation",
        "phase": "simulation",
        "rules_verified": False,
        "rules_source": "",
        "rules_verified_at": None,
        "rules_evidence_sha256": "",
        "rules_evidence_path": "",
        "costs_verified": False,
        "costs_source": "",
        "costs_verified_at": None,
        "costs_evidence_sha256": "",
        "costs_evidence_path": "",
    }


def config_hash(config):
    if not isinstance(config, Mapping):
        raise TypeError("INVALID_CONFIG_TYPE")
    raw = json.dumps(
        dict(config), sort_keys=True, ensure_ascii=False,
        separators=(",", ":"), allow_nan=False,
    )
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _nonempty_string(value):
    return isinstance(value, str) and bool(value.strip()) and value == value.strip()


def _finite_number(value):
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(value)
    )


def _valid_session(value):
    if not isinstance(value, str) or not re.fullmatch(r"\d{2}:\d{2}-\d{2}:\d{2}", value):
        return False
    start, end = value.split("-")
    try:
        sh, sm = map(int, start.split(":"))
        eh, em = map(int, end.split(":"))
    except ValueError:
        return False
    return sh < 24 and sm < 60 and eh < 24 and em < 60 and (sh, sm) != (eh, em)



def _verify_evidence_file(label, path_value, expected_hash):
    if not _nonempty_string(path_value):
        return label + "_EVIDENCE_PATH_MISSING"
    path = Path(path_value)
    if path.is_symlink() or not path.is_file():
        return label + "_EVIDENCE_FILE_MISSING_OR_UNSAFE"
    try:
        raw = path.read_bytes()
    except OSError:
        return label + "_EVIDENCE_FILE_UNREADABLE"
    if not raw:
        return label + "_EVIDENCE_FILE_EMPTY"
    actual = hashlib.sha256(raw).hexdigest()
    if actual != expected_hash:
        return label + "_EVIDENCE_SHA256_MISMATCH"
    return None

def validate_ftmo_config(config):
    if not isinstance(config, Mapping):
        return {"valid": False, "reason": "INVALID_CONFIG_TYPE"}

    missing = [key for key in REQUIRED_FIELDS if key not in config]
    if missing:
        return {"valid": False, "reason": "MISSING_FIELDS", "missing": missing}

    type_errors = []
    for key, expected in REQUIRED_FIELDS.items():
        value = config[key]
        if key in INTEGER_FIELDS:
            valid_type = type(value) is int
        elif key == "restricted_news_events":
            valid_type = type(value) is bool
        elif key in ("account_size", "profit_target", "max_daily_loss",
                     "max_total_loss", "max_position_size", *COST_FIELDS):
            valid_type = _finite_number(value)
        else:
            valid_type = isinstance(value, expected)
        if not valid_type:
            type_errors.append(key)
    if type_errors:
        return {"valid": False, "reason": "TYPE_OR_FINITE_ERRORS", "fields": type_errors}

    for key in ("version", "platform", "challenge_type", "phase"):
        if not _nonempty_string(config[key]):
            return {"valid": False, "reason": "EMPTY_TEXT_FIELD", "field": key}

    invalid_positive = [key for key in POSITIVE_NUMERIC_FIELDS if config[key] <= 0]
    if invalid_positive:
        return {"valid": False, "reason": "INVALID_NUMERIC_LIMITS", "fields": invalid_positive}

    invalid_costs = [key for key in COST_FIELDS if config[key] < 0]
    if invalid_costs:
        return {"valid": False, "reason": "INVALID_COSTS", "fields": invalid_costs}

    for key in INTEGER_FIELDS:
        if config[key] <= 0:
            return {"valid": False, "reason": "INVALID_INTEGER_LIMIT", "field": key}

    if config["max_daily_loss"] > config["max_total_loss"]:
        return {"valid": False, "reason": "DAILY_LOSS_GT_TOTAL_LOSS"}

    for key in ("allowed_symbols", "restricted_symbols", "allowed_sessions"):
        values = config[key]
        if any(not _nonempty_string(v) for v in values):
            return {"valid": False, "reason": "INVALID_LIST_VALUE", "field": key}
        if len(values) != len(set(values)):
            return {"valid": False, "reason": "DUPLICATE_LIST_VALUE", "field": key}

    if not config["allowed_symbols"]:
        return {"valid": False, "reason": "NO_ALLOWED_SYMBOLS"}
    if set(config["allowed_symbols"]) & set(config["restricted_symbols"]):
        return {"valid": False, "reason": "SYMBOL_ALLOW_DENY_CONFLICT"}
    if not config["allowed_sessions"] or any(not _valid_session(v) for v in config["allowed_sessions"]):
        return {"valid": False, "reason": "INVALID_ALLOWED_SESSIONS"}

    if config.get("rules_verified") is not True:
        return {"valid": False, "reason": "FTMO_RULESET_NOT_VERIFIED"}
    if not _nonempty_string(config.get("rules_source")):
        return {"valid": False, "reason": "RULE_SOURCE_MISSING"}
    if not _nonempty_string(config.get("rules_verified_at")):
        return {"valid": False, "reason": "RULE_TIMESTAMP_MISSING"}
    try:
        rules_timestamp = datetime.fromisoformat(config["rules_verified_at"].replace("Z", "+00:00"))
    except ValueError:
        return {"valid": False, "reason": "RULE_TIMESTAMP_INVALID"}
    if rules_timestamp.tzinfo is None or rules_timestamp.utcoffset() is None:
        return {"valid": False, "reason": "RULE_TIMESTAMP_NOT_TIMEZONE_AWARE"}
    rules_hash = config.get("rules_evidence_sha256")
    if not isinstance(rules_hash, str) or not re.fullmatch(r"[0-9a-fA-F]{64}", rules_hash):
        return {"valid": False, "reason": "RULE_EVIDENCE_SHA256_INVALID"}
    rules_file_error = _verify_evidence_file("RULE", config.get("rules_evidence_path"), rules_hash.lower())
    if rules_file_error:
        return {"valid": False, "reason": rules_file_error}

    if config.get("costs_verified") is not True:
        return {"valid": False, "reason": "COST_MODEL_NOT_VERIFIED"}
    if not _nonempty_string(config.get("costs_source")):
        return {"valid": False, "reason": "COST_SOURCE_MISSING"}
    if not _nonempty_string(config.get("costs_verified_at")):
        return {"valid": False, "reason": "COST_TIMESTAMP_MISSING"}
    try:
        costs_timestamp = datetime.fromisoformat(config["costs_verified_at"].replace("Z", "+00:00"))
    except ValueError:
        return {"valid": False, "reason": "COST_TIMESTAMP_INVALID"}
    if costs_timestamp.tzinfo is None or costs_timestamp.utcoffset() is None:
        return {"valid": False, "reason": "COST_TIMESTAMP_NOT_TIMEZONE_AWARE"}
    costs_hash = config.get("costs_evidence_sha256")
    if not isinstance(costs_hash, str) or not re.fullmatch(r"[0-9a-fA-F]{64}", costs_hash):
        return {"valid": False, "reason": "COST_EVIDENCE_SHA256_INVALID"}
    costs_file_error = _verify_evidence_file("COST", config.get("costs_evidence_path"), costs_hash.lower())
    if costs_file_error:
        return {"valid": False, "reason": costs_file_error}

    try:
        digest = config_hash(config)
    except (TypeError, ValueError, OverflowError):
        return {"valid": False, "reason": "CONFIG_NOT_CANONICALLY_SERIALIZABLE"}
    return {
        "valid": True,
        "reason": "FTMO_CONFIG_OK",
        "hash": digest,
        "version": config["version"],
        "cost_source": config["costs_source"],
    }


def save_default_ftmo_config(path="mind_trader/config/ftmo_ruleset.json"):
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        json.dumps(default_ftmo_config(), ensure_ascii=False, indent=2, allow_nan=False),
        encoding="utf-8",
    )
    return str(target)


def load_ftmo_config(path="mind_trader/config/ftmo_ruleset.json"):
    target = Path(path)
    if not target.exists():
        return None, {"valid": False, "reason": "CONFIG_FILE_NOT_FOUND"}
    try:
        config = json.loads(
            target.read_text(encoding="utf-8"),
            parse_constant=lambda token: (_ for _ in ()).throw(ValueError("NONFINITE_JSON_NUMBER")),
        )
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        return None, {"valid": False, "reason": "CONFIG_PARSE_FAILED", "detail": str(exc)}
    return config, validate_ftmo_config(config)


def _validate_trade(trade):
    if not isinstance(trade, Mapping):
        return False, "INVALID_TRADE_TYPE"
    required = ("symbol", "daily_trades", "daily_pnl", "total_pnl", "risk_amount", "stop")
    missing = [key for key in required if key not in trade]
    if missing:
        return False, "TRADE_FIELDS_MISSING:" + ",".join(missing)
    if not _nonempty_string(trade["symbol"]):
        return False, "TRADE_SYMBOL_INVALID"
    if type(trade["daily_trades"]) is not int or trade["daily_trades"] < 0:
        return False, "TRADE_COUNT_INVALID"
    for key in ("daily_pnl", "total_pnl", "risk_amount", "stop"):
        if not _finite_number(trade[key]):
            return False, "TRADE_NUMBER_INVALID:" + key
    if trade["risk_amount"] < 0 or trade["stop"] <= 0:
        return False, "TRADE_RISK_OR_STOP_INVALID"
    return True, ""


def audit_rule_application(
    trade, config, path="mind_trader/reports/P8.46_ftmo_rule_audit.json"
):
    validation = validate_ftmo_config(config)
    checks = {"config_valid": validation["valid"]}
    reasons = []
    if not validation["valid"]:
        reasons.append(validation["reason"])
    else:
        trade_valid, trade_reason = _validate_trade(trade)
        checks["trade_valid"] = trade_valid
        if not trade_valid:
            reasons.append(trade_reason)
        else:
            checks.update({
                "symbol_allowed": trade["symbol"] in config["allowed_symbols"],
                "symbol_not_restricted": trade["symbol"] not in config["restricted_symbols"],
                "daily_trades_ok": trade["daily_trades"] < config["max_daily_trades"],
                "risk_inside_daily_limit": (
                    abs(trade["daily_pnl"]) + trade["risk_amount"] <= config["max_daily_loss"]
                ),
                "risk_inside_total_limit": (
                    abs(trade["total_pnl"]) + trade["risk_amount"] <= config["max_total_loss"]
                ),
                "has_stop": trade["stop"] > 0,
            })

    report = {
        "audit_ts": datetime.now().astimezone().isoformat(),
        "config_validation": validation,
        "config_hash": validation.get("hash"),
        "config_version": config.get("version") if isinstance(config, Mapping) else None,
        "trade": (
            {
                key: (None if isinstance(value, float) and not math.isfinite(value) else value)
                for key, value in trade.items()
                if isinstance(value, (str, int, float, bool)) or value is None
            }
            if isinstance(trade, Mapping) else None
        ),
        "checks": checks,
        "reasons": reasons,
        "production": "BLOCKED",
        "edge_claim": "NONE",
    }
    report["decision"] = (
        "ALLOW_FTMO_SIMULATION"
        if checks.get("config_valid") is True
        and checks.get("trade_valid") is True
        and all(value is True for key, value in checks.items() if key != "trade_valid")
        else "BLOCK_FTMO_SIMULATION"
    )

    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.is_symlink():
        raise ValueError("UNSAFE_AUDIT_OUTPUT_PATH")
    temporary = target.with_name(target.name + ".tmp")
    temporary.write_text(
        json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False),
        encoding="utf-8",
    )
    os.replace(temporary, target)
    return report
