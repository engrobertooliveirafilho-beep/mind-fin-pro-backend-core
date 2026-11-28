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
    key = read_dpapi_key(os.environ["MIND_STRATEGY_KEY_PATH"])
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
    enforce_monotonic(os.environ["MIND_STRATEGY_STATE_PATH"], registry._issued, hashlib.sha256(raw).hexdigest(), key)
    return registry

def state_mac(key, issued, digest):
    raw = json.dumps([issued, digest], separators=(",", ":")).encode()
    return hmac.new(key, b"registry-floor-v1\x00" + raw, hashlib.sha256).hexdigest()

def enforce_monotonic(path, issued, digest, key):
    """Serialize updates across processes; state directory must be externally protected."""
    import sqlite3
    from pathlib import Path
    if not Path(path).is_file():
        raise ValueError("REGISTRY_STATE_NOT_PROVISIONED")
    db = sqlite3.connect(path, timeout=5, isolation_level=None)
    try:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT issued, digest, mac FROM registry_floor WHERE id=1").fetchone()
        if row is None:
            raise ValueError("REGISTRY_STATE_MISSING")
        if not hmac.compare_digest(state_mac(key, row[0], row[1]), row[2]):
            raise ValueError("REGISTRY_STATE_AUTH_FAILED")
        previous = datetime.fromisoformat(row[0])
        if issued < previous or (issued == previous and digest != row[1]):
            raise ValueError("REGISTRY_MONOTONIC_VIOLATION")
        db.execute("UPDATE registry_floor SET issued=?, digest=?, mac=? WHERE id=1", (issued.isoformat(), digest, state_mac(key, issued.isoformat(), digest)))
        db.commit()
    finally:
        db.close()

def read_dpapi_key(path):
    """Decrypt a CurrentUser DPAPI blob without shell or environment plaintext."""
    import ctypes as ct
    from ctypes import wintypes as wt
    from pathlib import Path
    class Blob(ct.Structure):
        _fields_ = [("cbData", wt.DWORD), ("pbData", ct.POINTER(ct.c_ubyte))]
    raw = Path(path).read_bytes()
    buf = (ct.c_ubyte * len(raw)).from_buffer_copy(raw)
    src, dst = Blob(len(raw), buf), Blob()
    crypt = ct.WinDLL("crypt32", use_last_error=True)
    kernel = ct.WinDLL("kernel32", use_last_error=True)
    decrypt = crypt.CryptUnprotectData
    decrypt.argtypes = [ct.POINTER(Blob), ct.c_void_p, ct.c_void_p, ct.c_void_p, ct.c_void_p, wt.DWORD, ct.POINTER(Blob)]
    decrypt.restype = wt.BOOL
    kernel.LocalFree.argtypes = [ct.c_void_p]
    kernel.LocalFree.restype = ct.c_void_p
    if not decrypt(ct.byref(src), None, None, None, None, 1, ct.byref(dst)):
        raise ct.WinError(ct.get_last_error())
    try:
        if dst.cbData != 32:
            raise ValueError("INVALID_DPAPI_KEY_LENGTH")
        return ct.string_at(dst.pbData, dst.cbData)
    finally:
        ct.memset(dst.pbData, 0, dst.cbData)
        kernel.LocalFree(dst.pbData)
