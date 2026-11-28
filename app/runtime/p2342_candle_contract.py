"""Strict causal input contract; digest must come from an independent trusted manifest."""
import hashlib
import hmac
import json
import math
from datetime import datetime, timedelta, timezone

PERIODS = {"M1": 1, "M5": 5, "M15": 15, "H1": 60}

def utc(value):
    if not isinstance(value, str):
        raise ValueError("TIMESTAMP_TYPE")
    t = datetime.fromisoformat(value)
    if t.utcoffset() != timedelta(0):
        raise ValueError("UTC_REQUIRED")
    return t

def validate_candles(payload, expected_sha256, symbol, timeframe, as_of):
    if timeframe not in PERIODS or not isinstance(symbol, str) or not symbol:
        raise ValueError("IDENTITY_INVALID")
    cutoff = utc(as_of)
    if cutoff > datetime.now(timezone.utc):
        raise ValueError("FUTURE_CUTOFF")
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")
    digest = hashlib.sha256(raw).hexdigest()
    if not isinstance(expected_sha256, str) or not hmac.compare_digest(digest, expected_sha256):
        raise ValueError("DIGEST_MISMATCH")
    # Work from the exact serialized snapshot that was hashed.
    data = json.loads(raw)
    if data["symbol"] != symbol or data["timeframe"] != timeframe:
        raise ValueError("IDENTITY_MISMATCH")
    rows = data["candles"]
    if not isinstance(rows, list) or not rows:
        raise ValueError("EMPTY_CANDLES")
    period = timedelta(minutes=PERIODS[timeframe])
    previous = None
    for row in rows:
        opened = utc(row["open_time"])
        closed = utc(row["close_time"])
        if closed - opened != period or closed > cutoff:
            raise ValueError("UNCLOSED_OR_INVALID_CANDLE")
        if previous is not None and opened < previous:
            raise ValueError("OVERLAP_OR_DUPLICATE")
        previous = closed
        if any(type(row[k]) not in (float, int) or not math.isfinite(row[k]) or row[k] <= 0 for k in ("open","high","low","close")):
            raise ValueError("INVALID_OHLC")
        if not row["low"] <= min(row["open"], row["close"]) <= max(row["open"], row["close"]) <= row["high"]:
            raise ValueError("INVALID_RANGE")
    return {"symbol": symbol, "timeframe": timeframe, "as_of": cutoff.isoformat(),
            "sha256": digest, "candles": rows}
