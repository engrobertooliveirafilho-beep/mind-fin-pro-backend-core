"""Authenticate candle manifests using an independently provisioned HMAC key."""
import hashlib
import hmac
import json
from app.runtime.p2342_candle_contract import validate_candles

def authenticate_candles(payload, manifest, signature, trusted_keys, symbol, timeframe, as_of):
    if not isinstance(manifest, dict) or set(manifest) != {"key_id", "symbol", "timeframe", "as_of", "sha256"}:
        raise ValueError("MANIFEST_SCHEMA")
    if any(not isinstance(manifest[k], str) or not manifest[k] for k in manifest):
        raise ValueError("MANIFEST_FIELD_TYPE")
    key = trusted_keys.get(manifest["key_id"])
    if not isinstance(key, bytes) or len(key) < 32:
        raise ValueError("UNTRUSTED_KEY")
    raw = json.dumps(manifest, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")
    expected = hmac.new(key, raw, hashlib.sha256).hexdigest()
    if not isinstance(signature, str) or not hmac.compare_digest(expected, signature):
        raise ValueError("MANIFEST_AUTH_FAILED")
    if (manifest["symbol"], manifest["timeframe"], manifest["as_of"]) != (symbol, timeframe, as_of):
        raise ValueError("MANIFEST_IDENTITY_MISMATCH")
    return validate_candles(payload, manifest["sha256"], symbol, timeframe, as_of)
