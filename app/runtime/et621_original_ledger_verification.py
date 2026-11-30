"""Offline original-ledger verification; caller must supply independently trusted expected hash."""
import csv
import hashlib
import io
from decimal import Decimal, InvalidOperation

class LedgerBlocked(ValueError):
    pass

def number(value):
    if isinstance(value, (bool, float)):
        raise LedgerBlocked("unsafe numeric representation")
    try:
        n = Decimal(str(value))
    except (ValueError, InvalidOperation) as exc:
        raise LedgerBlocked("invalid decimal") from exc
    if not n.is_finite():
        raise LedgerBlocked("nonfinite decimal")
    return n

def verify_original_csv(raw, expected_sha256, *, edge_id):
    if not isinstance(raw, bytes) or not raw:
        raise LedgerBlocked("original raw CSV bytes required")
    if not isinstance(expected_sha256, str) or len(expected_sha256) != 64:
        raise LedgerBlocked("trusted expected SHA256 required")
    digest = hashlib.sha256(raw).hexdigest()
    if digest != expected_sha256.lower():
        raise LedgerBlocked("SHA256 mismatch")
    try:
        content = raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise LedgerBlocked("unsupported CSV encoding") from exc
    reader = csv.DictReader(io.StringIO(content, newline=""))
    if reader.fieldnames is None or not {"trade_id", "edge_id", "pnl"}.issubset(reader.fieldnames):
        raise LedgerBlocked("missing trade identity/PnL columns")
    rows = list(reader)
    if not rows:
        raise LedgerBlocked("empty ledger")
    seen = set()
    for row in rows:
        if not row["trade_id"] or row["trade_id"] in seen or row["edge_id"] != edge_id:
            raise LedgerBlocked("duplicate/missing trade or mismatched edge")
        seen.add(row["trade_id"])
        number(row["pnl"])
    return {"sha256": digest, "edge_id": edge_id, "rows": rows}

def convert_points_to_account_currency(verified, *, symbol, volume_lots, money_per_point_per_lot, contract_source_sha256, account_currency, source_currency):
    if not verified or not verified.get("rows") or not verified.get("sha256"):
        raise LedgerBlocked("verified ledger required")
    if not symbol or not account_currency or account_currency != source_currency:
        raise LedgerBlocked("unreconciled currency conversion")
    if not isinstance(contract_source_sha256, str) or len(contract_source_sha256) != 64:
        raise LedgerBlocked("contract source hash required")
    volume = number(volume_lots)
    rate = number(money_per_point_per_lot)
    if volume <= 0 or rate <= 0:
        raise LedgerBlocked("invalid lot or point value")
    return [{"trade_id": r["trade_id"], "edge_id": r["edge_id"], "pnl": str(number(r["pnl"]) * volume * rate), "pnl_unit": "account_currency", "mode": "PAPER_ONLY", "real_orders": "FORBIDDEN"} for r in verified["rows"]]


def convert_ftmo_points_scenario(raw, expected_sha256, *, edge_id, symbol,
                                 volume_lots, metadata_path):
    """Current-specification research only; never historical monetary proof."""
    from mind_trader.app.backtest.causal_financial_authority import load_ftmo_contract_metadata
    verified = verify_original_csv(raw, expected_sha256, edge_id=edge_id)
    spec = load_ftmo_contract_metadata(metadata_path, symbol=symbol)
    if spec["trade_calc_mode"] != 0:
        raise LedgerBlocked("unsupported FTMO calculation mode")
    if spec["profit_currency"] != spec["account_currency"]:
        raise LedgerBlocked("historical FX authority required")
    volume = number(volume_lots)
    minimum, maximum, step = (
        number(str(spec[key])) for key in ("volume_min", "volume_max", "volume_step")
    )
    if not minimum <= volume <= maximum or (volume - minimum) % step:
        raise LedgerBlocked("invalid FTMO lot size")
    rate = number(str(spec["point"])) * number(str(spec["trade_contract_size"]))
    for row in verified["rows"]:
        if row.get("symbol") != symbol or row.get("pnl_unit") != "points":
            raise LedgerBlocked("unverified ledger symbol or PnL unit")
    return {
        "source_sha256": spec["source_sha256"],
        "ledger_sha256": verified["sha256"],
        "captured_at": spec["captured_at"],
        "symbol": symbol,
        "account_currency": spec["account_currency"],
        "paper_only": True,
        "historical_costs_verified": False,
        "monetary_authority_verified": False,
        "promotion_allowed": False,
        "rows": [
            {"trade_id": row["trade_id"], "edge_id": edge_id,
             "pnl": str(number(row["pnl"]) * volume * rate),
             "pnl_unit": "account_currency", "mode": "PAPER_ONLY",
             "real_orders": "FORBIDDEN"}
            for row in verified["rows"]
        ]
    }
