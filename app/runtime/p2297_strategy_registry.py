"""Authenticated, expiring strategy registry; keys provisioned outside repository."""
import hashlib
import hmac
import json
from datetime import datetime, timezone

class StrategyRegistry:
    def __init__(self, payload, signature, key):
        if type(key) is not bytes or len(key) < 32:
            raise ValueError("INVALID_KEY")
        raw = json.dumps(payload, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
        if not isinstance(signature, str) or not hmac.compare_digest(hmac.new(key, raw, hashlib.sha256).hexdigest(), signature):
            raise ValueError("REGISTRY_AUTH_FAILED")
        data = json.loads(raw)
        if set(data) != {"issued_at", "expires_at", "strategies"}:
            raise ValueError("REGISTRY_SCHEMA")
        self._issued = datetime.fromisoformat(data["issued_at"])
        self._expires = datetime.fromisoformat(data["expires_at"])
        self._records = {}
        self._check_time()
        if not isinstance(data["strategies"], list):
            raise ValueError("INVALID_STRATEGIES")
        for row in data["strategies"]:
            if set(row) != {"strategy_id","symbol","family","confirmation","execution_status"}:
                raise ValueError("RECORD_SCHEMA")
            if any(type(v) is not str or not v.strip() or v != v.strip() for v in row.values()):
                raise ValueError("RECORD_FIELD")
            if row["strategy_id"] in self._records:
                raise ValueError("DUPLICATE_STRATEGY")
            if row["execution_status"] not in {"PAPER_WATCH_ONLY","PAPER_EXECUTION_APPROVED","BLOCKED"}:
                raise ValueError("INVALID_STATUS")
            self._records[row["strategy_id"]] = row

    def _check_time(self):
        now = datetime.now(timezone.utc)
        if not self._issued <= now < self._expires:
            raise ValueError("REGISTRY_EXPIRED_OR_FUTURE")

    def __call__(self, strategy_id):
        self._check_time()
        return dict(self._records[strategy_id])

def load_operational_registry():
    """Read externally provisioned key and pinned registry envelope; never log secrets."""
    import os
    from pathlib import Path
    key = bytes.fromhex(os.environ["MIND_STRATEGY_KEY_HEX"])
    raw = Path(os.environ["MIND_STRATEGY_REGISTRY_PATH"]).read_bytes()
    if not hmac.compare_digest(hashlib.sha256(raw).hexdigest(), os.environ["MIND_STRATEGY_REGISTRY_SHA256"]):
        raise ValueError("REGISTRY_PIN_MISMATCH")
    envelope = json.loads(raw)
    if set(envelope) != {"payload", "signature"}:
        raise ValueError("ENVELOPE_SCHEMA")
    registry = StrategyRegistry(envelope["payload"], envelope["signature"], key)
    # Independently maintained minimum issuance timestamp; mandatory for operational use.
    floor = datetime.fromisoformat(os.environ["MIND_STRATEGY_MIN_ISSUED_AT"])
    if floor.utcoffset() is None or registry._issued < floor:
        raise ValueError("REGISTRY_ROLLBACK")
    return registry
